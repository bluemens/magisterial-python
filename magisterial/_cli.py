# The `magisterial` command. One subcommand today: sync.

from __future__ import annotations

import argparse
import os
import sys
import time
from typing import List, Optional, Sequence

import httpx

from ._client import Magisterial
from ._exceptions import APIConnectionError, APIStatusError, MagisterialError, RateLimitError
from ._version import __version__

DATABASE_ENV = "MAGISTERIAL_SYNC_DATABASE_URL"
_EXAMPLES = """\
examples:
  magisterial sync --to "$DATABASE_URL" --sports mens-soccer,womens-soccer
  magisterial sync --to "$DATABASE_URL" --watch            keep going, every 5 minutes
  magisterial sync --to "$DATABASE_URL" --tables teams,players,games --seasons 2026,2027
  magisterial sync --to "$DATABASE_URL" --add play-by-play --plan
  magisterial sync verify --to "$DATABASE_URL"

Settings are remembered: after the first run, --to is enough. The API key is
read from MAGISTERIAL_API_KEY. A test key (mag_test_...) syncs the sandbox.
"""


def _say(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def _waiting(response: httpx.Response) -> None:
    """Say why nothing is happening while the client waits out a rate limit,
    and stop for one that is not worth waiting for (a used-up month)."""
    if response.status_code != 429:
        return
    try:
        seconds = float(response.headers.get("Retry-After") or 1)
    except ValueError:
        seconds = 1
    if seconds > 300:
        response.read()
        raise RateLimitError(response)
    if seconds >= 2:
        _say(f"  waiting {seconds:.0f} s for your plan's request limit")


def _list(value: str) -> List[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def _size(size: float) -> str:
    for unit in ("B", "KB", "MB"):
        if size < 1000:
            return f"{size:,.0f} {unit}"
        size /= 1000
    return f"{size:,.1f} GB"


def _every(value: str) -> int:
    units = {"s": 1, "m": 60, "h": 3600}
    try:
        seconds = int(float(value[:-1]) * units[value[-1]]) if value[-1:] in units else int(value) * 60
    except ValueError:
        raise argparse.ArgumentTypeError("write it like 5m, 1h or 90s")
    if seconds < 60:
        raise argparse.ArgumentTypeError("the shortest is 1m")
    return seconds


def _spoken(seconds: int) -> str:
    for size, unit in ((3600, "hour"), (60, "minute"), (1, "second")):
        if seconds % size == 0:
            number = seconds // size
            return f"every {unit}" if number == 1 else f"every {number:,} {unit}s"
    raise AssertionError


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="magisterial", description="The magisterial command line.")
    parser.add_argument("--version", action="version", version=f"magisterial {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    sync = commands.add_parser(
        "sync", help="keep a copy of the dataset in your Postgres database", epilog=_EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Load the dataset into one schema of your Postgres database, then keep it current. "
                    "Nothing outside that schema is touched.")
    sync.add_argument("action", nargs="?", choices=("verify",), help="verify: compare every row with what was published")
    sync.add_argument("--to", metavar="URL", default=os.environ.get(DATABASE_ENV),
                      help=f"the database, postgresql://user:password@host/database (or set {DATABASE_ENV})")
    sync.add_argument("--schema", default="magisterial", help="the schema to keep the copy in (default: magisterial)")
    what = sync.add_argument_group("what to copy (remembered; 'all' goes back to everything)")
    what.add_argument("--sports", type=_list, help="e.g. mens-soccer,womens-soccer")
    what.add_argument("--divisions", type=_list, help="e.g. D1,D3")
    what.add_argument("--seasons", type=_list, help="e.g. 2026,2027")
    what.add_argument("--tables", type=_list, help="only these tables or groups")
    what.add_argument("--add", type=_list, metavar="TABLES",
                      help="opt-in tables or groups on top of the usual ones: play-by-play, results")
    what.add_argument("--skip-columns", type=_list, metavar="TABLE.COLUMN", help="columns to leave out")
    what.add_argument("--replace-sports", action="store_true",
                      help="use up this month's one replacement if the chosen sports have to change")
    how = sync.add_argument_group("how")
    how.add_argument("--watch", action="store_true", help="keep running, and apply changes as they are published")
    how.add_argument("--every", type=_every, default=300, metavar="TIME", help="with --watch, how often (default: 5m)")
    how.add_argument("--plan", action="store_true", help="show what would be downloaded, and stop")
    how.add_argument("--yes", action="store_true", help="do not ask before a download over 1 GB")
    how.add_argument("--list-tables", action="store_true", help="list the published tables, and stop")
    check = sync.add_argument_group("verify")
    check.add_argument("--quick", action="store_true", help="compare the stored checksums, not every value")
    check.add_argument("--repair", action="store_true", help="load again whatever differs")
    return parser


def _choose_sports(client: Magisterial, wanted: Optional[Sequence[str]], replace: bool) -> None:
    """Make the account's chosen sports cover the ones asked for."""
    held = client.sync.sports()
    if held.included is None:
        return
    chosen = set(held.sports)
    asked = set(wanted) if wanted is not None else chosen
    if not asked:
        raise MagisterialError(f"Your plan includes {held.included} sport{'s' if held.included != 1 else ''}. "
                               "Choose with --sports, e.g. --sports mens-soccer")
    if asked <= chosen and len(chosen) <= held.included:
        return
    if len(chosen | asked) <= held.included:
        client.sync.set_sports(sorted(chosen | asked))
        _say(f"This account now syncs {', '.join(sorted(chosen | asked))}.")
        return
    if chosen and len(chosen) <= held.included and len(asked) <= held.included and not replace:
        raise MagisterialError(
            f"This account syncs {', '.join(sorted(chosen))}, and its plan includes {held.included}. Changing to "
            f"{', '.join(sorted(asked))} replaces what it has, which can be done once a month. "
            "Add --replace-sports to do it.")
    client.sync.set_sports(sorted(asked))
    _say(f"This account now syncs {', '.join(sorted(asked))}.")


def _settings(args: argparse.Namespace, saved):
    """The saved settings with whatever was given on the command line."""
    from .sync import Settings

    given = {}
    for name in ("sports", "divisions", "seasons", "tables"):
        value = getattr(args, name)
        if value is not None:
            given[name] = None if value == ["all"] else tuple(sorted(set(value)))
    if args.skip_columns is not None:
        given["skip_columns"] = () if args.skip_columns in (["all"], ["none"]) else tuple(sorted(set(args.skip_columns)))
    base = saved or Settings()
    if args.tables is not None or args.add:
        # --tables says what to copy afresh; --add is on top of what there is.
        given["add"] = tuple(sorted({*(base.add if args.tables is None else ()), *(args.add or ())}))
    return Settings(**{**{f: getattr(base, f) for f in Settings.__dataclass_fields__}, **given})


def _list_tables(client: Magisterial) -> int:
    from .sync import Feed

    with Feed(client) as feed:
        for t in feed.tables().values():
            note = {"plan_required": " (not in your plan)", "key_scope_required": " (your key lacks the scope)"}.get(
                t.unavailable_reason or "", "")
            print(f"{t.name:32} {('[' + t.group + '] ') if t.group else ''}{t.description}{note}")
    return 0


def _show_plan(plan) -> int:
    for name, rows, size in plan:
        _say(f"  {name:32} {rows:>13,} {'row ' if rows == 1 else 'rows'}  {_size(size):>9}")
    total = sum(size for _, _, size in plan)
    _say(f"  to download: {_size(total)}" if plan else "  nothing to download")
    return total


def _once(copy, args: argparse.Namespace) -> None:
    before, compared = copy.version, copy.needs_compare
    if compared:
        _say("Working out what to download...")
        total = _show_plan(copy.plan())
        if args.plan:
            return
        if total > 1e9 and not args.yes:
            if not sys.stdin.isatty():
                raise MagisterialError("That is over 1 GB. Run again with --yes to load it.")
            if input("Load it? [y/N] ").strip().lower() not in ("y", "yes"):
                raise MagisterialError("Nothing was loaded.")
    elif args.plan:
        _say("The copy is loaded. A run would apply what changed since "
             f"version {copy.version}.")
        return
    version = copy.update()
    _say(f"Up to date at version {version}." if version != before or compared else f"Already up to date at version {version}.")


def _sync(args: argparse.Namespace) -> int:
    try:
        from .sync import PostgresSync
        from .sync._rows import count
    except ImportError as exc:
        raise MagisterialError(str(exc)) from None
    client = Magisterial(max_retries=5, http_client=httpx.Client(timeout=60, event_hooks={"response": [_waiting]}))
    if args.list_tables:
        return _list_tables(client)
    if not args.to:
        raise MagisterialError(f"Say which database: --to postgresql://... or set {DATABASE_ENV}.")

    with PostgresSync(client, args.to, schema=args.schema, log=lambda m: _say("  " + m)) as opened:
        saved = opened.settings if opened.has_settings else None
    settings = _settings(args, saved)
    if args.action == "verify" and saved is None:
        raise MagisterialError(f"There is no copy in the schema {args.schema} yet.")
    _choose_sports(client, settings.sports, args.replace_sports)

    with PostgresSync(client, args.to, schema=args.schema, settings=settings, log=lambda m: _say("  " + m)) as copy:
        _once(copy, args)
        if args.action == "verify":
            wrong = copy.verify(quick=args.quick, repair=args.repair)
            for m in wrong:
                _say(f"  {m.table}: part {m.part} holds {count(m.rows, 'row')}, published {m.expected_rows:,}"
                     + (", with different values" if m.rows == m.expected_rows else ""))
            if wrong and not args.repair:
                _say("1 part differs. Add --repair to load it again." if len(wrong) == 1
                     else f"{len(wrong):,} parts differ. Add --repair to load them again.")
                return 1
            _say("Repaired." if wrong else _matches(settings, args.quick))
            return 0
        if args.plan or not args.watch:
            return 0
        listed = copy.feed.listed
    return _watch(client, args, settings, listed)


def _matches(settings, quick: bool) -> str:
    """What was found equal, and no more than was compared."""
    if quick:
        return "Every stored checksum matches. Leave out --quick to compare the values."
    partly = sorted({name.partition(".")[0] for name in settings.skip_columns})
    if not partly:
        return "Every row matches."
    return (f"Every row matches. Only the stored checksums could be compared for {', '.join(partly)}, "
            "which you copy without some columns.")


def _watch(client: Magisterial, args: argparse.Namespace, settings, listed) -> int:
    """A connection per round, so a restarted database is no more than a missed one."""
    from .sync import PostgresSync, SyncError

    _say(f"Watching, {_spoken(args.every)}. Ctrl-C stops it; the next run carries on from here.")
    failures = 0
    while True:
        time.sleep(args.every if not failures else min(args.every, 30 * 2 ** min(failures, 5)))
        try:
            with PostgresSync(client, args.to, schema=args.schema, settings=settings,
                              log=lambda m: _say(f"{time.strftime('%H:%M:%S')} {m}")) as copy:
                copy.feed.use_tables(listed)
                copy.update()
                listed = copy.feed.listed
            failures = 0
        except RateLimitError as exc:
            if (exc.retry_after or 0) > 300:
                raise
            failures += 1
            _say(f"{time.strftime('%H:%M:%S')} {exc} Trying again.")
        except (SyncError, APIConnectionError, OSError) as exc:
            failures += 1
            _say(f"{time.strftime('%H:%M:%S')} {exc} Trying again.")
        except APIStatusError as exc:
            if exc.status_code < 500:
                raise
            failures += 1
            _say(f"{time.strftime('%H:%M:%S')} {exc} Trying again.")
        except Exception as exc:  # noqa: BLE001 - the driver's errors, without importing it here
            if type(exc).__module__.split(".")[0] != "psycopg":
                raise
            failures += 1
            _say(f"{time.strftime('%H:%M:%S')} The database refused: {str(exc).strip()} Trying again.")


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return _sync(args)
    except KeyboardInterrupt:
        _say("Stopped. Run it again to carry on.")
        return 130
    except MagisterialError as exc:
        _say(f"Error: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
