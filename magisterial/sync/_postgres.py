# The copy in a Postgres database: one schema of ours, everything else theirs.
#
# Each table carries `_part`, the part its row came from, which is what makes
# the whole thing safe to stop and repeat: a row is only ever removed by the
# part it is in now, so a row that moves between parts survives whichever half
# is applied first. `_sync` holds the settings and the version; `_sync_parts`
# each part's version and checksum.
#
#   compare   first run, changed settings, or a version too old: load the
#             parts that differ, each in its own transaction
#   changes   otherwise: apply what each version changed, in one transaction

from __future__ import annotations

import io
import itertools
import json
from dataclasses import asdict, dataclass
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Set, Tuple

import psycopg
import pyarrow as pa
import pyarrow.csv as pacsv
import pyarrow.parquet as pq
from psycopg import sql

from .._client import Magisterial
from ._feed import HASH, OP, Change, Feed, Part, StaleLink, SyncError, Table, Version, VersionExpired
from ._rows import add_checksums, count, json_value, row_checksum

PART, DELETED = "_part", "deleted_at"
STATE, PARTS = "_sync", "_sync_parts"
_TYPES = {"int": "bigint", "float": "double precision", "text": "text", "bool": "boolean", "date": "date",
          "timestamp": "timestamptz", "json": "jsonb"}
# Columns people join on, indexed once the first load is done.
_JOINED = ("person_id", "player_id", "coach_id", "team_id", "school_id", "game_id", "home_team_id", "away_team_id")
_LOCK = 1296125785
_BATCH = 50_000
Log = Callable[[str], None]


class AnotherSyncRunning(SyncError):
    """Another process is syncing this schema."""


@dataclass(frozen=True)
class Settings:
    """What a copy holds. ``None`` is everything the key can sync (for
    ``tables``: every table that is not opt-in, new ones included as they are
    published). ``add`` are tables or groups on top of those. ``skip_columns``
    are 'table.column', left out of the copy."""

    sports: Optional[Tuple[str, ...]] = None
    divisions: Optional[Tuple[str, ...]] = None
    seasons: Optional[Tuple[str, ...]] = None
    tables: Optional[Tuple[str, ...]] = None
    add: Tuple[str, ...] = ()
    skip_columns: Tuple[str, ...] = ()

    @classmethod
    def of(cls, raw: Dict[str, Any]) -> "Settings":
        return cls(**{k: tuple(v) if v is not None else None for k, v in raw.items() if k in cls.__annotations__})


@dataclass(frozen=True)
class Mismatch:
    """A part of the copy that is not what was published."""

    table: str
    part: int
    rows: int
    expected_rows: int


@dataclass
class _Held:
    id: int
    table: str
    place: Tuple[Any, ...]
    version: int
    rows: int
    checksum: int


class PostgresSync:
    """Keep a copy of the dataset in one schema of a Postgres database.

    >>> with PostgresSync(client, "postgresql://...", settings=Settings(sports=("mens-soccer",))) as copy:
    ...     copy.update()   # load it, or bring it up to date
    ...     copy.verify()   # [] when every row is as published

    ``settings`` left out keeps the ones the copy already has.
    """

    def __init__(self, client: Magisterial, dsn: str, *, schema: str = "magisterial",
                 settings: Optional[Settings] = None, log: Log = lambda _: None) -> None:
        self.client, self.schema, self.log = client, schema, log
        # No prepared statements or session state: works through a transaction pooler.
        try:
            self.db = psycopg.connect(dsn, autocommit=True, prepare_threshold=None, connect_timeout=20,
                                      application_name="magisterial-sync")
        except psycopg.ProgrammingError:
            # The driver repeats an address it cannot read, password and all.
            raise SyncError("The database address could not be read. It looks like "
                            "postgresql://user:password@host:5432/database") from None
        except psycopg.Error as exc:
            raise SyncError(f"Could not connect to the database: {str(exc).strip()}") from None
        self.version: Optional[int] = None
        self._planned = False
        self.settings = settings or Settings()
        self._saved: Optional[Settings] = None
        self._load_state()
        if settings is None and self._saved is not None:
            self.settings = self._saved
        self.feed = Feed(client, sports=self.settings.sports, divisions=self.settings.divisions,
                         seasons=self.settings.seasons, tables=self.settings.tables)

    def close(self) -> None:
        self.feed.close()
        self.db.close()

    def __enter__(self) -> "PostgresSync":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    @property
    def has_settings(self) -> bool:
        """Whether a copy was ever started here."""
        return self._saved is not None

    # -- names -------------------------------------------------------------

    def _table(self, name: str) -> sql.Composed:
        return sql.SQL("{}.{}").format(sql.Identifier(self.schema), sql.Identifier(name))

    def _columns(self, table: Table) -> List[Tuple[str, str]]:
        skipped = {c.split(".", 1)[1] for c in self.settings.skip_columns if c.split(".", 1)[0] == table.name}
        return [(n, k) for n, k in table.columns if n not in skipped]

    def _wanted(self) -> List[Table]:
        """The tables these settings cover, which the feed is then asked for."""
        every = self.feed.tables()
        chosen, add = self.settings.tables, self.settings.add
        groups = {t.group for t in every.values() if t.group}
        unknown = [n for n in (*(chosen or ()), *add) if n not in every and n not in groups]
        if unknown:
            raise SyncError(f"Unknown tables: {', '.join(unknown)}. `magisterial sync --list-tables` shows them.")
        if chosen is None:
            chosen = tuple(t.name for t in every.values() if t.available and not t.opt_in)
        wanted = [t for t in every.values() if not {t.name, t.group}.isdisjoint((*chosen, *add))]
        if add:
            self.feed.filters["tables"] = ",".join(dict.fromkeys((*chosen, *add)))
        for name in self.settings.skip_columns:
            table, _, column = name.partition(".")
            if table not in every or column not in dict(every[table].columns):
                raise SyncError(f"There is no column {name}.")
            if column in every[table].key or column == every[table].scope:
                raise SyncError(f"{name} identifies the table's rows and cannot be left out.")
        return wanted

    # -- state -------------------------------------------------------------

    def _exists(self) -> bool:
        return self.db.execute("SELECT to_regclass(%s) IS NOT NULL",
                               (f'"{self.schema}"."{STATE}"',)).fetchone()[0]

    def _load_state(self) -> None:
        if self._exists():
            row = self.db.execute(sql.SQL("SELECT version, settings FROM {}").format(self._table(STATE))).fetchone()
            if row:
                self.version, self._saved = row[0], Settings.of(row[1])

    def _held(self) -> Dict[int, _Held]:
        rows = self.db.execute(sql.SQL("SELECT part, table_name, place, version, rows, checksum FROM {}").format(
            self._table(PARTS))).fetchall()
        return {r[0]: _Held(r[0], r[1], _place(r[2]), r[3], r[4], r[5]) for r in rows}

    def _transaction(self):
        return _Transaction(self)

    def _set_version(self, version: Optional[int]) -> None:
        self.db.execute(
            sql.SQL("INSERT INTO {} (id, version, settings, synced_at) VALUES (1, %s, %s, now()) ON CONFLICT (id) DO "
                    "UPDATE SET version = EXCLUDED.version, settings = EXCLUDED.settings, "
                    "synced_at = EXCLUDED.synced_at").format(self._table(STATE)),
            (version, json.dumps(asdict(self.settings))))

    def _set_part(self, part: Part, version: int) -> None:
        self.db.execute(
            sql.SQL("INSERT INTO {} (part, table_name, place, version, rows, checksum) VALUES (%s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT (part) DO UPDATE SET version = EXCLUDED.version, rows = EXCLUDED.rows, "
                    "checksum = EXCLUDED.checksum").format(self._table(PARTS)),
            (part.id, part.table, json.dumps(part.place), version, part.rows, part.checksum))

    # -- structure ---------------------------------------------------------

    def _prepare(self, wanted: Sequence[Table]) -> bool:
        """Create what is missing: the schema, the tables, new columns. Nothing
        is ever dropped. Whether a table was created."""
        created = False
        with self._transaction():
            exists = self.db.execute("SELECT to_regnamespace(%s) IS NOT NULL", (f'"{self.schema}"',)).fetchone()[0]
            if not exists:
                try:
                    self.db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(self.schema)))
                except psycopg.errors.InsufficientPrivilege:
                    raise SyncError(f"This login may not create the schema {self.schema}. Create it yourself, "
                                    f"owned by this login, and run again.") from None
            elif not self._exists():
                taken = self.db.execute("SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                                        "WHERE n.nspname = %s AND c.relkind IN ('r', 'p', 'v', 'm')",
                                        (self.schema,)).fetchone()[0]
                if taken:
                    raise SyncError(f"The schema {self.schema} already holds {count(taken, 'table')} that Sync did not make. "
                                    "Choose another with --schema.")
            self.db.execute(sql.SQL("CREATE TABLE IF NOT EXISTS {} (id int PRIMARY KEY, version bigint, "
                                    "settings jsonb NOT NULL, synced_at timestamptz NOT NULL)").format(self._table(STATE)))
            self.db.execute(sql.SQL("CREATE TABLE IF NOT EXISTS {} (part bigint PRIMARY KEY, table_name text NOT NULL, "
                                    "place jsonb NOT NULL, version bigint NOT NULL, rows bigint NOT NULL, "
                                    "checksum bigint NOT NULL)").format(self._table(PARTS)))
            held: Dict[str, set] = {}
            for name, column in self.db.execute(
                    "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = %s",
                    (self.schema,)):
                held.setdefault(name, set()).add(column)
            for table in wanted:
                if table.name in held:
                    for name, kind in self._columns(table):
                        if name not in held[table.name]:
                            self.log(f"adding the new column {table.name}.{name}")
                            self.db.execute(sql.SQL("ALTER TABLE {} ADD COLUMN {} {}").format(
                                self._table(table.name), sql.Identifier(name), sql.SQL(_TYPES[kind])))
                    continue
                created = True
                columns = [sql.SQL("{} {}").format(sql.Identifier(n), sql.SQL(_TYPES[k]))
                           for n, k in self._columns(table)]
                columns += [sql.SQL("{} bigint").format(sql.Identifier(HASH)), sql.SQL("{} bigint").format(sql.Identifier(PART))]
                if table.keep_deleted:
                    columns.append(sql.SQL("{} timestamptz").format(sql.Identifier(DELETED)))
                if table.key:
                    columns.append(sql.SQL("PRIMARY KEY ({})").format(_names(table.key)))
                self.db.execute(sql.SQL("CREATE TABLE {} ({})").format(self._table(table.name), sql.SQL(", ").join(columns)))
                self.db.execute(sql.SQL("COMMENT ON TABLE {} IS {}").format(
                    self._table(table.name), sql.Literal(table.description)))
                self.db.execute(sql.SQL("CREATE INDEX ON {} ({})").format(self._table(table.name), sql.Identifier(PART)))
                if table.scope:
                    self.db.execute(sql.SQL("CREATE INDEX ON {} ({})").format(
                        self._table(table.name), sql.Identifier(table.scope)))
        return created

    def _index(self, wanted: Sequence[Table]) -> None:
        """Indexes for joining, after the load they would have slowed."""
        for table in wanted:
            lead = table.key[0] if table.key else table.scope
            for name, _ in self._columns(table):
                if name in _JOINED and name != lead and not table.opt_in:
                    self.db.execute(sql.SQL("CREATE INDEX IF NOT EXISTS {} ON {} ({})").format(
                        sql.Identifier(f"{table.name}_{name}_sync"[-63:]), self._table(table.name), sql.Identifier(name)))

    # -- writing -----------------------------------------------------------

    def _copy_in(self, target: sql.Composable, path: str, columns: Sequence[str], part: Optional[int]) -> None:
        names = list(columns) + ([PART] if part is not None else [])
        with self.db.cursor() as cur, pq.ParquetFile(path) as file, cur.copy(
                sql.SQL("COPY {} ({}) FROM STDIN (FORMAT csv)").format(target, _names(names))) as copy:
            # A file written before a column was added does not have it.
            held = [c for c in columns if c in file.schema_arrow.names]
            for batch in file.iter_batches(batch_size=_BATCH, columns=held):
                arrays = [batch.column(batch.schema.get_field_index(c)) if c in held else pa.nulls(batch.num_rows)
                          for c in columns]
                if part is not None:
                    arrays.append(pa.repeat(pa.scalar(part, pa.int64()), batch.num_rows))
                out = io.BytesIO()
                pacsv.write_csv(pa.table(arrays, names=names), out, pacsv.WriteOptions(include_header=False))
                copy.write(out.getvalue())

    def _stage(self, table: Table, path: str, *, change: bool) -> sql.Composable:
        """The file's rows in a temporary table, gone at the end of the transaction."""
        self._known(table, path)
        stage = sql.Identifier("_magisterial_load")
        columns = self._columns(table)
        self.db.execute(sql.SQL("DROP TABLE IF EXISTS pg_temp.{}").format(stage))
        self.db.execute(sql.SQL("CREATE TEMP TABLE {} ({}{}, {} bigint) ON COMMIT DROP").format(
            stage, sql.SQL("{} text, ").format(sql.Identifier(OP)) if change else sql.SQL(""),
            sql.SQL(", ").join(sql.SQL("{} {}").format(sql.Identifier(n), sql.SQL(_TYPES[k])) for n, k in columns),
            sql.Identifier(HASH)))
        self._copy_in(stage, path, ([OP] if change else []) + [n for n, _ in columns] + [HASH], None)
        self.db.execute(sql.SQL("ANALYZE {}").format(stage))
        return stage

    @staticmethod
    def _known(table: Table, path: str) -> None:
        extra = set(pq.read_schema(path).names) - {n for n, _ in table.columns} - {HASH, OP}
        if extra:  # published moments before the API lists it
            raise SyncError(f"{table.name} has just gained a column ({', '.join(sorted(extra))}). Run again in a few minutes.")

    def _put(self, table: Table, stage: sql.Composable, part: int, where: sql.Composable = sql.SQL("")) -> None:
        names = [n for n, _ in self._columns(table)] + [HASH]
        statement = sql.SQL("INSERT INTO {} AS t ({}, {}) SELECT {}, {} FROM {} s {}").format(
            self._table(table.name), _names(names), sql.Identifier(PART), _names(names), sql.Literal(part), stage, where)
        if table.key:
            compared = [n for n in names if n not in table.key] + [PART]
            sets = [sql.SQL("{0} = EXCLUDED.{0}").format(sql.Identifier(n)) for n in compared]
            if table.keep_deleted:
                sets.append(sql.SQL("{} = NULL").format(sql.Identifier(DELETED)))
            statement += sql.SQL(" ON CONFLICT ({}) DO UPDATE SET {} WHERE ({}) IS DISTINCT FROM ({}){}").format(
                _names(table.key), sql.SQL(", ").join(sets),
                sql.SQL(", ").join(sql.SQL("t.{}").format(sql.Identifier(n)) for n in compared),
                sql.SQL(", ").join(sql.SQL("EXCLUDED.{}").format(sql.Identifier(n)) for n in compared),
                sql.SQL(" OR t.{} IS NOT NULL").format(sql.Identifier(DELETED)) if table.keep_deleted else sql.SQL(""))
        self.db.execute(statement)

    def _remove(self, table: Table, parts: Sequence[int], where: sql.Composable = sql.SQL(""), *,
                forget: bool = False) -> None:
        """Take rows out of the parts. A school, team, person, player, coach or
        game stays, marked deleted, unless the settings no longer cover it."""
        if table.keep_deleted and not forget:
            verb = sql.SQL("UPDATE {} AS t SET {} = now(), {} = NULL").format(
                self._table(table.name), sql.Identifier(DELETED), sql.Identifier(PART))
        else:
            verb = sql.SQL("DELETE FROM {} AS t").format(self._table(table.name))
        self.db.execute(verb + sql.SQL(" WHERE t.{} = ANY(%s) {}").format(sql.Identifier(PART), where), (list(parts),))

    def _load_part(self, table: Table, part: Part, path: str, replaces: Sequence[int], *, empty: bool) -> None:
        """Make the copy's rows of the part the file's, inside a transaction."""
        columns = [n for n, _ in self._columns(table)] + [HASH]
        self._known(table, path)
        if table.scope:
            if not empty:
                self._remove(table, [part.id, *replaces])
            self._copy_in(self._table(table.name), path, columns, part.id)
            return
        if empty:
            try:
                with self.db.transaction():
                    self._copy_in(self._table(table.name), path, columns, part.id)
                return
            except psycopg.errors.UniqueViolation:
                pass  # a row moved here from a part already loaded: merge instead
        stage = self._stage(table, path, change=False)
        self._put(table, stage, part.id)
        self._remove(table, [part.id, *replaces], sql.SQL("AND NOT EXISTS (SELECT 1 FROM {} s WHERE {})").format(
            stage, _same(table.key)))

    def _apply_delta(self, table: Table, change: Change, path: str) -> None:
        stage = self._stage(table, path, change=True)
        op = sql.SQL("s.{}").format(sql.Identifier(OP))
        if table.key:
            self._remove(table, [change.part.id], sql.SQL("AND EXISTS (SELECT 1 FROM {} s WHERE {} = 'delete' AND {})").format(
                stage, op, _same(table.key)))
            self._put(table, stage, change.part.id, sql.SQL("WHERE {} = 'upsert'").format(op))
        else:
            self._remove(table, [change.part.id], sql.SQL("AND t.{0} IN (SELECT s.{0} FROM {1} s)").format(
                sql.Identifier(table.scope or ""), stage))
            self._put(table, stage, change.part.id, sql.SQL("WHERE {} = 'replace'").format(op))

    # -- the two ways to be current ---------------------------------------

    def plan(self) -> List[Tuple[str, int, int]]:
        """(table, rows, bytes) still to download for a full comparison."""
        self._wanted()
        self._planned = True
        held = self._held() if self._exists() else {}
        again = self._reloaded(self._saved or self.settings)
        totals: Dict[str, List[int]] = {}
        for part in self.feed.parts(links=False)[1]:
            have = held.get(part.id)
            if have and part.table not in again and (have.rows, have.checksum) == (part.rows, part.checksum):
                continue
            total = totals.setdefault(part.table, [0, 0])
            total[0] += part.rows
            total[1] += part.bytes
        return [(name, rows, size) for name, (rows, size) in totals.items()]

    @property
    def needs_compare(self) -> bool:
        return self.version is None or self._saved != self.settings

    def update(self) -> int:
        """Load the copy, or bring it up to date. The version it is at."""
        if not self.needs_compare:
            try:
                return self._follow()
            except VersionExpired:
                self.log("the copy is older than the changes kept; comparing it instead")
            except (StaleLink, _PartNotHeld):
                self.log("comparing the copy with what is published")
        if not self._planned:
            self.feed.refresh_tables()  # a long-running sync sees columns added since it started
        self._planned = False
        wanted = self._wanted()
        self._prepare(wanted)
        for attempt in range(20):  # each round keeps what the one before loaded
            try:
                return self._compare(wanted)
            except StaleLink:
                if attempt == 19:
                    raise
                self.log("renewing the download links")
        raise AssertionError

    def _compare(self, wanted: Sequence[Table]) -> int:
        tables = {t.name: t for t in wanted}
        with self._transaction():
            self._recolumn(self._saved or self.settings)
            self._set_version(None)
        self._saved, self.version = self.settings, None
        held = self._held()
        by_place: Dict[Tuple[Any, ...], List[int]] = {}
        for h in held.values():
            by_place.setdefault(h.place, []).append(h.id)
        empty = {t.name: not any(h.table == t.name for h in held.values()) and self.db.execute(
            sql.SQL("SELECT NOT EXISTS (SELECT 1 FROM {})").format(self._table(t.name))).fetchone()[0] for t in wanted}
        version, parts = self.feed.parts()
        seen, replaced = set(), set()

        def differing() -> Iterator[Part]:
            for part in parts:
                seen.add(part.id)
                have = held.get(part.id)
                if have is None or (have.rows, have.checksum) != (part.rows, part.checksum):
                    yield part
                elif have.version != part.version:
                    with self._transaction():
                        self._set_part(part, part.version)

        done: Dict[str, int] = {}
        for part, path in self.feed.files(differing(), lambda p: p):
            old = [i for i in by_place.get(part.place, ()) if i != part.id]
            with self._transaction():
                self._load_part(tables[part.table], part, path or "", old, empty=empty[part.table])
                self._forget_parts(old)
                self._set_part(part, part.version)
            replaced.update(old)
            done[part.table] = done.get(part.table, 0) + part.rows
            self.log(f"{part.table} {part.season or ''} {'/'.join(part.divisions)}: {count(done[part.table], 'row')}")
        gone = [h for h in held.values() if h.id not in seen and h.id not in replaced]
        every = self.feed.tables()
        for h in gone:
            with self._transaction():
                if h.table in every:
                    # Not published any more, or not asked for any more.
                    self._remove(every[h.table], [h.id], forget=not self._covers(h, tables))
                self._forget_parts([h.id])
        self._index(wanted)
        with self._transaction():
            self._set_version(version)
        self._saved, self.version = self.settings, version
        return version

    def _recolumn(self, before: Settings) -> None:
        """After a change of skipped columns: empty the ones skipped now, and
        load again the tables whose skipped ones are wanted."""
        now, then = set(self.settings.skip_columns), set(before.skip_columns)
        for name in now - then:
            table, _, column = name.partition(".")
            if self.db.execute("SELECT 1 FROM information_schema.columns WHERE table_schema = %s AND table_name = %s "
                               "AND column_name = %s", (self.schema, table, column)).fetchone():
                self.db.execute(sql.SQL("UPDATE {0} SET {1} = NULL WHERE {1} IS NOT NULL").format(
                    self._table(table), sql.Identifier(column)))
        again = self._reloaded(before)
        if again:
            self.db.execute(sql.SQL("UPDATE {} SET rows = -1 WHERE table_name = ANY(%s)").format(self._table(PARTS)),
                            (sorted(again),))

    def _reloaded(self, before: Settings) -> Set[str]:
        """The tables to load again because a column they left out is wanted."""
        return {name.partition(".")[0] for name in set(before.skip_columns) - set(self.settings.skip_columns)}

    def _covers(self, held: _Held, tables: Dict[str, Table]) -> bool:
        """Whether the settings still ask for what the part held."""
        _, sports, divisions, season, _ = held.place
        asked = {d.upper() for d in self.settings.divisions or ()}
        if "D1" in asked:
            asked |= {"D1-FBS", "D1-FCS"}
        return (held.table in tables
                and (not sports or self.settings.sports is None or bool(set(sports) & set(self.settings.sports)))
                and (not divisions or not asked or bool(set(divisions) & asked))
                and (not season or not self.settings.seasons or season in self.settings.seasons))

    def _forget_parts(self, parts: Sequence[int]) -> None:
        if parts:
            self.db.execute(sql.SQL("DELETE FROM {} WHERE part = ANY(%s)").format(self._table(PARTS)), (list(parts),))

    def _follow(self) -> int:
        """Apply what changed. The tables are only asked for when something did,
        so a sync with nothing to do is one request."""
        assert self.version is not None
        known = self.feed.listed is not None
        if self.settings.add:
            self._wanted()  # the feed is asked for these tables by name
        steps = self.feed.changes(self.version)
        first = next(steps, None)
        if first is None:
            # --add expands the default tables into an explicit list. An old
            # list can exclude the only table that changed. Recheck it before
            # advancing past a new version, without polling on quiet rounds.
            if (known and self.settings.add and self.settings.tables is None
                    and self.feed.newest is not None and self.feed.newest > self.version):
                self.feed.refresh_tables()
                if self._prepare(self._wanted()):
                    raise _PartNotHeld()
            return self._reach_newest()
        if known:
            self.feed.refresh_tables()
        if self._prepare(self._wanted()):
            raise _PartNotHeld()  # a table that is new here may have older rows
        tables, held = self.feed.tables(), self._held()
        for step in itertools.chain([first], steps):
            self._apply(step, tables, held)
            self.version = step.version
            touched = sorted({c.part.table for c in step.changes})
            self.log(f"version {step.version}: {count(sum(c.rows for c in step.changes), 'row')} in {', '.join(touched)}")
        return self._reach_newest()

    def _reach_newest(self) -> int:
        assert self.version is not None
        newest = self.feed.newest
        if newest is not None and newest > self.version:
            with self._transaction():
                self._set_version(newest)
            self.version = newest
        return self.version

    def _apply(self, step: Version, tables: Dict[str, Table], held: Dict[int, _Held]) -> None:
        """One version, whole or not at all."""
        with self._transaction():
            for change, path in self.feed.files(step.changes, lambda c: c.part):
                part, table = change.part, tables[change.part.table]
                have = held.get(part.id)
                if have and have.version >= change.version:
                    continue  # loaded already, by a comparison that was newer
                if change.kind == "removed":
                    self._remove(table, [part.id])
                    self._forget_parts([part.id])
                    held.pop(part.id, None)
                    continue
                if change.kind == "delta":
                    if have is None:
                        raise _PartNotHeld()
                    self._apply_delta(table, change, path or "")
                else:
                    self._load_part(table, part, path or "", (), empty=False)
                self._set_part(part, change.version)
                held[part.id] = _Held(part.id, part.table, part.place, change.version, part.rows, part.checksum)
            self._set_version(step.version)

    # -- checking ----------------------------------------------------------

    def verify(self, *, quick: bool = False, repair: bool = False) -> List[Mismatch]:
        """The parts of the copy that are not what was published. Works each
        row's checksum out from its values; ``quick`` trusts the one stored
        beside them, as it must for a table with skipped columns. ``repair``
        loads those parts again."""
        self._prepare(self._wanted())
        tables = self.feed.tables()
        skipped = {c.split(".", 1)[0] for c in self.settings.skip_columns}
        wrong = []
        held = self._held()
        by_table: Dict[str, List[_Held]] = {}
        for h in held.values():
            by_table.setdefault(h.table, []).append(h)
        for name, parts in by_table.items():
            quickly = quick or name in skipped
            actual = self._stored(name) if quickly else self._recomputed(tables[name])
            for h in parts:
                rows, checksum = actual.get(h.id, (0, 0))
                if (rows, checksum) != (h.rows, h.checksum):
                    wrong.append(Mismatch(name, h.id, rows, h.rows))
            self.log(f"{name}: {count(sum(h.rows for h in parts), 'row')} compared")
        if wrong and repair:
            with self._transaction():
                self.db.execute(sql.SQL("UPDATE {} SET rows = -1 WHERE part = ANY(%s)").format(self._table(PARTS)),
                                ([m.part for m in wrong],))
                self._set_version(None)
            self.version = None
            self.update()
        return wrong

    def _stored(self, name: str) -> Dict[int, Tuple[int, int]]:
        rows = self.db.execute(sql.SQL("SELECT {0}, count(*), sum({1}::numeric) FROM {2} WHERE {0} IS NOT NULL GROUP BY 1").format(
            sql.Identifier(PART), sql.Identifier(HASH), self._table(name))).fetchall()
        return {part: (count, add_checksums([int(total or 0)])) for part, count, total in rows}

    def _recomputed(self, table: Table) -> Dict[int, Tuple[int, int]]:
        names = [n for n, _ in table.columns]
        json_at = [i for i, (_, kind) in enumerate(table.columns) if kind == "json"]
        out: Dict[int, List[int]] = {}
        with self.db.transaction(), self.db.cursor(name="magisterial_verify") as cur:
            cur.itersize = 20_000
            cur.execute(sql.SQL("SELECT {}, {} FROM {} WHERE {} IS NOT NULL").format(
                sql.Identifier(PART), _names(names), self._table(table.name), sql.Identifier(PART)))
            for part, *values in cur:
                for i in json_at:
                    values[i] = json_value(values[i])
                total = out.setdefault(part, [0, 0])
                total[0] += 1
                total[1] += row_checksum(dict(zip(names, values)))
        return {part: (rows, add_checksums([total])) for part, (rows, total) in out.items()}


class _PartNotHeld(SyncError):
    pass


class _Transaction:
    """A transaction that only one sync of the schema can be in, and only at
    the version this one last saw."""

    def __init__(self, owner: PostgresSync) -> None:
        self._owner = owner
        self._inner = owner.db.transaction()

    def __enter__(self) -> None:
        self._inner.__enter__()
        try:
            db, owner = self._owner.db, self._owner
            db.execute("SET LOCAL TIME ZONE 'UTC'")
            if not db.execute("SELECT pg_try_advisory_xact_lock(%s, hashtext(%s))", (_LOCK, owner.schema)).fetchone()[0]:
                raise AnotherSyncRunning(f"Another sync is writing to the schema {owner.schema}.")
            if owner._exists():
                row = db.execute(sql.SQL("SELECT version FROM {}").format(owner._table(STATE))).fetchone()
                if (row[0] if row else None) != owner.version:
                    raise AnotherSyncRunning(f"Another sync changed the schema {owner.schema} while this one ran.")
        except BaseException as exc:
            self._inner.__exit__(type(exc), exc, exc.__traceback__)
            raise

    def __exit__(self, *exc: Any) -> Any:
        return self._inner.__exit__(*exc)


def _names(names: Sequence[str]) -> sql.Composed:
    return sql.SQL(", ").join(sql.Identifier(n) for n in names)


def _same(key: Sequence[str]) -> sql.Composed:
    return sql.SQL(" AND ").join(sql.SQL("s.{0} = t.{0}").format(sql.Identifier(k)) for k in key)


def _place(raw: Any) -> Tuple[Any, ...]:
    return tuple(tuple(v) if isinstance(v, list) else v for v in raw)
