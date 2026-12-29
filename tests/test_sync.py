"""magisterial Sync: the change feed and the Postgres copy, against a stand-in
publisher that keeps the published rows in memory and works its files, versions
and checksums out the way the API's does. The copy's tests need a local
PostgreSQL (initdb on the PATH, or in PG_BIN) and are skipped without one."""

from __future__ import annotations

import os
import random
import shutil
import subprocess
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest

pa = pytest.importorskip("pyarrow")
pytest.importorskip("psycopg")

import psycopg  # noqa: E402
import pyarrow.parquet as pq  # noqa: E402

from magisterial import APIStatusError, _cli  # noqa: E402
from magisterial.sync import AnotherSyncRunning, Feed, PostgresSync, Settings, SyncError  # noqa: E402
from magisterial.sync._feed import StaleLink  # noqa: E402
from magisterial.sync._rows import _dumps, add_checksums, json_value, row_checksum  # noqa: E402

ARROW = {"int": pa.int64(), "float": pa.float64(), "text": pa.string(), "bool": pa.bool_(), "date": pa.date32(),
         "timestamp": pa.timestamp("us", tz="UTC"), "json": pa.string()}


def table(name, columns, *, key=(), scope=None, keep=False, group=None):
    return dict(name=name, description=f"The {name}'s table", columns=[tuple(c.split(":")) for c in columns.split()],
                key=list(key), scope=scope, keep_deleted=keep, opt_in=bool(group), group=group, available=True,
                unavailable_reason=None)


class Publisher:
    """The published dataset in memory, answering as client.sync does."""

    def __init__(self, folder):
        self.folder = folder
        self.specs = {t["name"]: t for t in (
            table("teams", "team_id:int name:text sport:text", key=("team_id",), keep=True),
            table("players", "player_id:int team_id:int name:text score:float seen:timestamp born:date extra:json ok:bool",
                  key=("player_id",), keep=True),
            table("roster", "player_id:int season:text jersey:text", key=("player_id", "season")),
            table("lines", "game_id:int player_id:int goals:int", scope="game_id"),
            table("plays", "game_id:int seq:int text:text", scope="game_id", group="play-by-play"),
        )}
        # (table, sports, divisions, season) -> rows
        self.now, self.parts, self.log = {}, {}, []
        self.version, self.next_part, self.floor, self.files = 100, 1, 100, 0
        self.stale = 0
        self.asked = []  # the requests made, by name
        self.sync = self
        self.chosen, self.included, self.puts = [], None, []

    # -- publishing

    def _file(self, name, rows, op=False):
        spec = self.specs[name]
        fields = ([("_op", pa.string())] if op else []) + [(n, ARROW[k]) for n, k in spec["columns"]] + [("_hash", pa.int64())]
        kinds = dict(spec["columns"])
        out = []
        for row in rows:
            full = {**row, "_hash": None if row.get("_op") in ("delete", "clear") else self.checksum(row)}
            out.append({n: _dumps(full[n]) if kinds.get(n) == "json" and full.get(n) is not None else full.get(n) for n, _ in fields})
        self.files += 1
        path = self.folder / f"{self.files}.parquet"
        pq.write_table(pa.Table.from_pylist(out, schema=pa.schema(fields)), path)
        return str(path), path.stat().st_size

    @staticmethod
    def checksum(row):
        return row_checksum({k: v for k, v in row.items() if k != "_op"})

    def _identity(self, name, row):
        spec = self.specs[name]
        return tuple(row[k] for k in (spec["key"] or [spec["scope"]]))

    def publish(self):
        """One version for everything that differs."""
        self.version += 1
        for place in sorted(set(self.now) | set(self.parts)):
            name, rows, held = place[0], self.now.get(place) or [], self.parts.get(place)
            if not rows:
                if held:
                    del self.parts[place]
                    self._note("removed", {**held, "rows": 0, "checksum": 0, "bytes": 0, "url": None}, held["count"])
                continue
            total = add_checksums(self.checksum(r) for r in rows)
            if held and (held["checksum"], held["rows"]) == (total, len(rows)):
                continue
            url, size = self._file(name, rows)
            part = dict(id=held["id"] if held else self.next_part, table=name, sports=list(place[1]), divisions=list(place[2]),
                        season=place[3], split=None, rows=len(rows), bytes=size, checksum=total, version=self.version,
                        url=url, data=[dict(r) for r in rows], count=len(rows))
            self.next_part += not held
            self.parts[place] = part
            if held is None or len(rows) < 3:
                self._note("part", part, len(rows))
                continue
            old, new = {}, {}
            for store, source in ((old, held["data"]), (new, rows)):
                for r in source:
                    store.setdefault(self._identity(name, r), []).append(self.checksum(r))
            keyed = bool(self.specs[name]["key"])
            names = self.specs[name]["key"] or [self.specs[name]["scope"]]
            sent = [{"_op": "delete" if keyed else "clear", **dict(zip(names, i))} for i in old if i not in new]
            sent += [{"_op": "upsert" if keyed else "replace", **r} for r in rows
                     if sorted(old.get(self._identity(name, r), [])) != sorted(new[self._identity(name, r)])]
            url, size = self._file(name, sent, op=True)
            self._note("delta", {**part, "url": url, "bytes": size}, len(sent))

    def _note(self, kind, part, rows):
        self.log.append(SimpleNamespace(version=self.version, kind=kind, rows=rows,
                                        part=SimpleNamespace(**{**part, "checksum": str(part["checksum"]), "version": self.version})))

    # -- answering

    def tables(self):
        self.asked.append("tables")
        return SimpleNamespace(data=[SimpleNamespace(**{
            **t, "columns": [SimpleNamespace(name=n, type=k) for n, k in t["columns"]]}) for t in self.specs.values()])

    def _covers(self, part, f):
        def ok(name, held):
            return not f.get(name) or not held or bool(set(f[name].split(",")) & set(held))
        spec = self.specs[part.table]
        asked = f["tables"].split(",") if f.get("tables") else None
        return ((spec["name"] in asked or spec["group"] in asked) if asked else not spec["opt_in"]) and ok(
            "sports", part.sports) and ok("divisions", part.divisions) and ok("seasons", [part.season] if part.season else [])

    def _page(self, items, limit, cursor):
        at = int(cursor or 0)
        limit = min(limit or 2, 2)  # small pages, so paging is always exercised
        more = at + limit < len(items)
        return items[at:at + limit], str(at + limit) if more else None, more

    def snapshot(self, *, links=True, limit=None, cursor=None, **filters):
        items = [SimpleNamespace(**{**p, "checksum": str(p["checksum"]), "url": p["url"] if links else None})
                 for p in sorted(self.parts.values(), key=lambda p: p["id"])]
        data, after, more = self._page([p for p in items if self._covers(p, filters)], limit, cursor)
        return SimpleNamespace(version=self.version, data=data, next_cursor=after, has_more=more)

    def changes(self, *, after, limit=None, cursor=None, **filters):
        self.asked.append("changes")
        if after < self.floor or after > self.version:
            raise APIStatusError(httpx.Response(410, json={"error": {"code": "cursor_expired", "message": "too old"}}))
        items = [c for c in self.log if c.version > after and self._covers(c.part, filters)]
        data, cursor, more = self._page(items, limit, cursor)
        return SimpleNamespace(version=self.version, data=data, next_cursor=cursor, has_more=more)

    def sports(self):
        return SimpleNamespace(sports=self.chosen, included=self.included)

    def set_sports(self, sports):
        self.puts.append(sports)
        self.chosen = list(sports)

    # -- what a perfect copy holds

    def rows(self, name, **filters):
        out = []
        for part in self.parts.values():
            if part["table"] == name and self._covers(SimpleNamespace(**part), filters):
                out += part["data"]
        return sorted((_dumps({k: v for k, v in r.items() if v is not None}) for r in out))


@pytest.fixture
def published(tmp_path, monkeypatch):
    folder = tmp_path / "published"
    folder.mkdir()
    one = Publisher(folder)

    def download(self, url, path):
        if one.stale:
            one.stale -= 1
            raise StaleLink("ran out")
        shutil.copyfile(url, path)

    monkeypatch.setattr(Feed, "download", download)
    return one


def person(i, team=1, **more):
    return {"player_id": i, "team_id": team, "name": f"P{i}", **more}


MEN, WOMEN = ("mens-soccer",), ("womens-soccer",)


@pytest.fixture
def world(published):
    published.now = {
        ("teams", MEN, ("D1",), ""): [{"team_id": 1, "name": "Alder", "sport": "m"}],
        ("teams", WOMEN, ("D3",), ""): [{"team_id": 2, "name": "Birch", "sport": "w"}],
        ("players", MEN, ("D1",), ""): [person(i) for i in range(1, 6)],
        ("players", WOMEN, ("D3",), ""): [person(i, 2) for i in range(11, 16)],
        ("roster", MEN, ("D1",), "2026"): [{"player_id": i, "season": "2026", "jersey": str(i)} for i in range(1, 6)],
        ("lines", MEN, ("D1",), "2026"): [{"game_id": g, "player_id": p, "goals": 0} for g in (1, 2, 3) for p in (1, 2)],
        ("plays", MEN, ("D1",), "2026"): [{"game_id": 1, "seq": s, "text": "kick"} for s in range(4)],
    }
    published.publish()
    return published


# ---------------------------------------------------------------------------
# The checksum and the feed
# ---------------------------------------------------------------------------

def test_the_checksum_is_the_publishers():
    """The API's tests/test_dataset_sync.py holds the same rows and numbers."""
    rows = [
        {"id": 1, "name": "Zo\u00eb \"Z\" O'Neil", "score": 0.1, "ok": True, "day": date(2026, 9, 1),
         "at": datetime(2026, 9, 1, 18, 30, tzinfo=timezone(timedelta(hours=-4))),
         "extra": json_value({"b": [1.0, 2.5], "a": None})},
        {"id": 2, "name": "", "score": 5.0, "ok": False},
        {"id": 3, "name": None},
    ]
    assert [row_checksum(r) for r in rows] == [6221755370585016049, -5539174811326118, 3160750799589306508]


def test_the_feed_hands_over_rows_and_changes(world):
    with Feed(world, sports=["mens-soccer"], tables=["players", "lines"]) as feed:
        version, parts = feed.parts()
        rows = {p.table: list(feed.rows(p)) for p in parts}
        assert len(rows["players"]) == 5 and "_hash" not in rows["players"][0]
        world.now[("players", MEN, ("D1",), "")][0]["name"] = "Kai"
        world.now[("lines", MEN, ("D1",), "2026")] = [r for r in world.now[("lines", MEN, ("D1",), "2026")] if r["game_id"] != 2]
        world.publish()
        (step,) = feed.changes(after=version)
        done = [(op, c.part.table, row) for c in step.changes for op, row in feed.operations(c)]
        assert [(op, name) for op, name, _ in done] == [("clear", "lines"), ("upsert", "players")]
        assert done[0][2]["game_id"] == 2 and done[1][2]["name"] == "Kai"
        assert feed.newest == world.version


# ---------------------------------------------------------------------------
# The copy in Postgres
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def server(tmp_path_factory):
    folder = os.environ.get("PG_BIN") or os.path.dirname(shutil.which("initdb") or "")
    if not folder:
        pytest.skip("needs a local PostgreSQL")
    data = tmp_path_factory.mktemp("pg") / "data"
    env = {**os.environ, "LC_ALL": "C"}
    subprocess.run([f"{folder}/initdb", "-D", data, "-U", "postgres", "-A", "trust", "-E", "UTF8", "--locale=C"],
                   check=True, capture_output=True, env=env)
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    subprocess.run([f"{folder}/pg_ctl", "-D", data, "-w", "-l", f"{data}.log", "-o",
                    f"-p {port} -c listen_addresses=127.0.0.1 -c unix_socket_directories='' -c fsync=off", "start"],
                   check=True, capture_output=True, env=env)
    yield f"host=127.0.0.1 port={port} user=postgres"
    subprocess.run([f"{folder}/pg_ctl", "-D", data, "-m", "immediate", "stop"], check=True, capture_output=True, env=env)


@pytest.fixture
def dsn(server):
    with psycopg.connect(server + " dbname=postgres", autocommit=True) as db:
        db.execute("DROP DATABASE IF EXISTS customer")
        db.execute("CREATE DATABASE customer")
    return server + " dbname=customer"


def query(dsn, statement):
    with psycopg.connect(dsn, autocommit=True) as db:
        cur = db.execute(statement)
        return cur.fetchall() if cur.description else None


def sync(published, dsn, **settings):
    with PostgresSync(published, dsn, settings=Settings(**settings) if settings else None) as copy:
        return copy.update()


def held(published, dsn, name, **filters):
    """The copy's live rows, in the publisher's words."""
    columns = published.specs[name]["columns"]
    live = "WHERE _part IS NOT NULL"
    out = []
    with psycopg.connect(dsn) as db:
        db.execute("SET TIME ZONE 'UTC'")
        for values in db.execute(f"SELECT {', '.join(n for n, _ in columns)} FROM magisterial.{name} {live}"):
            out.append(_dumps({n: json_value(v) for (n, _), v in zip(columns, values) if v is not None}))
    return sorted(out)


def same(published, dsn, **filters):
    names = [n for n, t in published.specs.items() if not t["opt_in"]] if "tables" not in filters else filters["tables"].split(",")
    for name in names:
        # json_value turns a whole float into an int; compare both that way.
        want = sorted(_dumps(json_value(__import__("json").loads(r))) for r in published.rows(name, **filters))
        assert held(published, dsn, name) == [_dumps(json_value(__import__("json").loads(r))) for r in want] or \
            sorted(held(published, dsn, name)) == want, name


def test_it_loads_then_follows(world, dsn):
    assert sync(world, dsn) == world.version
    same(world, dsn)
    assert query(dsn, "SELECT to_regclass('magisterial.plays')") == [(None,)]
    world.now[("players", MEN, ("D1",), "")][2]["name"] = "Changed"
    world.publish()
    assert sync(world, dsn) == world.version
    same(world, dsn)


def test_values_survive_the_trip(world, dsn):
    world.now[("players", MEN, ("D1",), "")] = [
        person(1, score=0.1 + 0.2, seen=datetime(2026, 3, 1, 4, 5, 6, 789012, tzinfo=timezone.utc), born=date(2004, 2, 29),
               extra={"a": [1, 2.5, None, "x,\"y\"\n"], "b": {"c": True}}, ok=False),
        {"player_id": 2, "team_id": 1, "name": ""}, {"player_id": 3, "name": 'a,"b"\nc\\N \\. Ünï'},
        {"player_id": 2**53 + 1, "name": "NULL", "score": -1e-300}]
    world.publish()
    sync(world, dsn)
    same(world, dsn)
    assert query(dsn, "SELECT name IS NULL, name = '' FROM magisterial.players WHERE player_id = 2") == [(False, True)]
    with PostgresSync(world, dsn) as copy:
        assert copy.verify() == [] and copy.verify(quick=True) == []


def test_a_removed_player_stays_marked_and_a_removed_line_goes(world, dsn):
    sync(world, dsn)
    world.now[("players", MEN, ("D1",), "")].pop(0)
    world.now[("roster", MEN, ("D1",), "2026")].pop(0)
    world.publish()
    sync(world, dsn)
    assert query(dsn, "SELECT player_id, name FROM magisterial.players WHERE deleted_at IS NOT NULL") == [(1, "P1")]
    assert query(dsn, "SELECT count(*) FROM magisterial.roster") == [(4,)]
    world.now[("players", MEN, ("D1",), "")].append(person(1))
    world.publish()
    sync(world, dsn)
    assert query(dsn, "SELECT count(*) FROM magisterial.players WHERE deleted_at IS NOT NULL") == [(0,)]


def test_your_own_tables_and_links_are_left_alone(world, dsn):
    sync(world, dsn)
    query(dsn, "CREATE TABLE mine (id int PRIMARY KEY, player_id bigint REFERENCES magisterial.players)")
    query(dsn, "INSERT INTO mine VALUES (1, 1), (2, 2)")
    query(dsn, "CREATE VIEW magisterial.my_view AS SELECT name FROM magisterial.players")
    world.now[("players", MEN, ("D1",), "")] = [person(i, name="new") for i in range(2, 9)]
    world.publish()
    sync(world, dsn)
    assert query(dsn, "SELECT count(*) FROM mine m JOIN magisterial.players p USING (player_id)") == [(2,)]
    assert query(dsn, "SELECT count(*) FROM magisterial.my_view") == [(13,)]


def test_new_settings_load_and_drop_what_they_cover(world, dsn):
    sync(world, dsn, sports=("mens-soccer",))
    same(world, dsn, sports="mens-soccer")
    sync(world, dsn, sports=("womens-soccer",))
    same(world, dsn, sports="womens-soccer")
    # Not asked for any more is not the same as deleted.
    assert query(dsn, "SELECT count(*) FROM magisterial.players") == [(5,)]
    sync(world, dsn, tables=("teams", "play-by-play"))
    assert query(dsn, "SELECT count(*) FROM magisterial.plays") == [(4,)]
    assert query(dsn, "SELECT count(*) FROM magisterial.players") == [(0,)]
    assert sync(world, dsn) == world.version  # remembered
    assert query(dsn, "SELECT count(*) FROM magisterial.plays") == [(4,)]


def test_a_new_column_is_added_and_filled(world, dsn):
    sync(world, dsn)
    world.specs["teams"]["columns"].append(("mascot", "text"))
    for rows in (world.now[("teams", MEN, ("D1",), "")],):
        rows[0]["mascot"] = "Owl"
    world.publish()
    sync(world, dsn)
    assert query(dsn, "SELECT team_id, mascot FROM magisterial.teams ORDER BY 1") == [(1, "Owl"), (2, None)]
    same(world, dsn)


def test_nothing_new_costs_one_request(world, dsn):
    sync(world, dsn)
    world.asked.clear()
    sync(world, dsn)
    with PostgresSync(world, dsn) as copy:
        copy.update()
        copy.update()
    assert world.asked == ["changes"] * 3


def test_a_table_published_later_is_picked_up(world, dsn):
    """Whether or not opt-in tables were added to the usual ones, and with the
    rows it had before this copy first heard of it."""
    sync(world, dsn, add=("play-by-play",))
    world.specs["venues"] = table("venues", "venue_id:int name:text", key=("venue_id",))
    world.now[("venues", MEN, ("D1",), "")] = [{"venue_id": i, "name": f"V{i}"} for i in range(1, 6)]
    world.publish()
    world.now[("teams", MEN, ("D1",), "")][0]["name"] = "Renamed"
    world.publish()
    sync(world, dsn)
    assert query(dsn, "SELECT count(*) FROM magisterial.venues") == [(5,)]
    assert query(dsn, "SELECT count(*) FROM magisterial.plays") == [(4,)]
    with PostgresSync(world, dsn) as copy:
        assert copy.settings.tables is None and copy.verify() == []


def test_a_watcher_with_an_extra_discovers_a_new_table_as_the_only_change(world, dsn):
    with PostgresSync(world, dsn, settings=Settings(add=("play-by-play",))) as copy:
        copy.update()
        world.specs["venues"] = table("venues", "venue_id:int name:text", key=("venue_id",))
        world.now[("venues", MEN, ("D1",), "")] = [{"venue_id": 1, "name": "Oak Field"}]
        world.publish()
        assert copy.update() == world.version
        assert query(dsn, "SELECT name FROM magisterial.venues") == [("Oak Field",)]
        assert copy.verify() == []


def test_the_last_page_reports_changes_published_during_pagination(world, monkeypatch):
    original = world.changes

    def changes(**filters):
        page = original(**filters)
        if page.has_more and not filters.get("cursor"):
            world.now[("teams", MEN, ("D1",), "")][0]["name"] = "Changed while paging"
            world.publish()
        return page

    monkeypatch.setattr(world, "changes", changes)
    with Feed(world, page_size=1) as feed:
        initial = world.version
        steps = list(feed.changes(after=world.floor))
        assert [s.version for s in steps] == [initial, initial + 1]
        assert feed.newest == steps[-1].version


def test_a_table_the_plan_gains_is_loaded_whole(world, dsn):
    world.specs["roster"]["available"] = False
    world.now, kept = {k: v for k, v in world.now.items() if k[0] != "roster"}, dict(world.now)
    parts, world.parts = dict(world.parts), {k: v for k, v in world.parts.items() if k[0] != "roster"}
    sync(world, dsn)
    world.specs["roster"]["available"] = True
    world.now, world.parts = kept, parts
    world.now[("teams", MEN, ("D1",), "")][0]["name"] = "Renamed"
    world.publish()
    sync(world, dsn)
    same(world, dsn)


def test_a_file_from_before_a_column_loads_without_it(world, dsn):
    world.specs["teams"]["columns"].append(("mascot", "text"))
    sync(world, dsn)
    same(world, dsn)


def test_columns_can_be_left_out_and_brought_back(world, dsn):
    sync(world, dsn, skip_columns=("players.name",))
    assert query(dsn, "SELECT count(*) FROM information_schema.columns WHERE table_schema = 'magisterial' "
                      "AND table_name = 'players' AND column_name = 'name'") == [(0,)]
    with PostgresSync(world, dsn) as copy:
        assert copy.verify() == []
    sync(world, dsn, sports=None)
    same(world, dsn)
    sync(world, dsn, skip_columns=("players.name",))
    assert query(dsn, "SELECT count(name) FROM magisterial.players") == [(0,)]
    with pytest.raises(SyncError, match="cannot be left out"):
        sync(world, dsn, skip_columns=("players.player_id",))


def test_a_copy_too_old_for_the_log_compares_instead(world, dsn):
    sync(world, dsn)
    world.now[("players", MEN, ("D1",), "")] = [person(i) for i in range(2, 7)]
    world.publish()
    world.log.clear()
    world.floor = world.version
    assert sync(world, dsn) == world.version
    same(world, dsn)
    assert query(dsn, "SELECT player_id FROM magisterial.players WHERE deleted_at IS NOT NULL") == [(1,)]


def test_a_rebuilt_dataset_replaces_the_copy(world, dsn):
    """The sandbox starts its numbers again: every part has a new id."""
    sync(world, dsn)
    world.parts, world.log, world.next_part = {}, [], 5000
    world.version = world.floor = 9000
    world.now[("players", MEN, ("D1",), "")].pop()
    world.publish()
    sync(world, dsn)
    same(world, dsn)


def test_damage_is_found_and_repaired(world, dsn):
    sync(world, dsn)
    query(dsn, "UPDATE magisterial.players SET name = 'mine now' WHERE player_id = 2")
    query(dsn, "DELETE FROM magisterial.lines WHERE game_id = 1 AND player_id = 1")
    with PostgresSync(world, dsn) as copy:
        assert {m.table for m in copy.verify()} == {"players", "lines"}
        assert {m.table for m in copy.verify(quick=True)} == {"lines"}
        copy.verify(repair=True)
        assert copy.verify() == []
    same(world, dsn)


def test_links_that_ran_out_are_asked_for_again(world, dsn):
    world.stale = 3
    sync(world, dsn)
    same(world, dsn)


def test_a_stopped_load_carries_on(world, dsn, monkeypatch):
    real, loaded = PostgresSync._load_part, []

    def stop(self, table, part, *args, **kw):
        if len(loaded) == 3:
            raise KeyboardInterrupt
        loaded.append(part.id)
        real(self, table, part, *args, **kw)

    monkeypatch.setattr(PostgresSync, "_load_part", stop)
    with pytest.raises(KeyboardInterrupt):
        sync(world, dsn)
    first = list(loaded)
    loaded.clear()
    monkeypatch.setattr(PostgresSync, "_load_part", lambda self, table, part, *a, **k: (loaded.append(part.id), real(self, table, part, *a, **k)))
    sync(world, dsn)
    assert not set(first) & set(loaded)
    same(world, dsn)


def test_two_at_once_is_refused(world, dsn):
    sync(world, dsn)
    world.now[("teams", MEN, ("D1",), "")][0]["name"] = "New"
    world.publish()
    with PostgresSync(world, dsn) as one, PostgresSync(world, dsn) as two:
        one.update()
        with pytest.raises(AnotherSyncRunning):
            two.update()
    same(world, dsn)


def test_a_schema_that_is_not_ours_is_left_alone(world, dsn):
    query(dsn, "CREATE SCHEMA magisterial")
    query(dsn, "CREATE TABLE magisterial.players (id int)")
    with pytest.raises(SyncError, match="did not make"):
        sync(world, dsn)


def test_an_unreadable_address_is_not_repeated(world):
    with pytest.raises(SyncError) as caught:
        PostgresSync(world, "postgresql//user:hunter2@host/db")
    assert "hunter2" not in str(caught.value)


@pytest.mark.parametrize("seed", range(12))
def test_any_history_ends_in_the_same_rows(published, dsn, seed):
    """Rows appear, change, vanish and move between parts at random; the copy
    is brought up to date at random moments, sometimes past the log's memory,
    sometimes with other settings. It always ends as what is published."""
    dice = random.Random(seed)
    places = [(t, s, d, y) for t, y in (("teams", ""), ("players", ""), ("roster", "2026"), ("lines", "2026"))
              for s in (MEN, WOMEN, MEN + WOMEN) for d in (("D1",), ("D3",))]
    where = {}
    settings = {}
    for _ in range(14):
        for _ in range(dice.randint(1, 25)):
            name = dice.choice(["teams", "players", "roster", "lines"])
            i = dice.randint(1, 12)
            spec = published.specs[name]
            identity = {"teams": {"team_id": i}, "players": {"player_id": i}, "roster": {"player_id": i, "season": "2026"},
                        "lines": {"game_id": i}}[name]
            at = where.pop((name, i), None)
            if at:
                published.now[at] = [r for r in published.now[at] if any(r[k] != v for k, v in identity.items())]
            if dice.random() < 0.25:
                continue
            place = at if at and dice.random() < 0.6 else dice.choice([p for p in places if p[0] == name])
            word = str(dice.randint(0, 3))
            rows = {"teams": [{**identity, "name": word}], "players": [{**identity, "name": word}],
                    "roster": [{**identity, "jersey": word}],
                    "lines": [{**identity, "player_id": n, "goals": dice.randint(0, 2)} for n in range(dice.randint(1, 3))]}[name]
            assert spec
            published.now.setdefault(place, []).extend(rows)
            where[(name, i)] = place
        published.publish()
        if dice.random() < 0.5:
            if dice.random() < 0.25:
                settings = dice.choice([{}, {"sports": MEN}, {"sports": WOMEN}, {"divisions": ("D3",)}])
            if dice.random() < 0.15:
                published.floor = published.version
            with PostgresSync(published, dsn, settings=Settings(**settings)) as copy:
                copy.update()
                assert copy.verify() == []
            same(published, dsn, **{k: ",".join(v) for k, v in settings.items()})


# ---------------------------------------------------------------------------
# The command
# ---------------------------------------------------------------------------

@pytest.fixture
def command(world, dsn, monkeypatch, capsys):
    monkeypatch.setattr(_cli, "Magisterial", lambda **_: world)

    def run(*args):
        code = _cli.main(["sync", "--to", dsn, *args])
        return code, capsys.readouterr().err
    return run


def test_the_command_loads_remembers_and_verifies(world, dsn, command):
    code, said = command("--sports", "mens-soccer")
    assert code == 0 and "Up to date at version" in said and "to download" in said
    same(world, dsn, sports="mens-soccer")
    assert "Already up to date" in command()[1]
    assert "Every row matches" in command("verify")[1]
    query(dsn, "DELETE FROM magisterial.lines WHERE game_id = 1")
    code, said = command("verify")
    assert code == 1 and "lines: part" in said
    assert command("verify", "--repair")[0] == 0 and command("verify")[0] == 0
    command("--add", "play-by-play")
    assert query(dsn, "SELECT count(*) FROM magisterial.plays") == [(4,)]
    same(world, dsn, sports="mens-soccer")
    command("--sports", "all")
    same(world, dsn)


def test_what_is_added_stays_on_top_of_the_usual_tables(world, dsn, command):
    def settings():
        with PostgresSync(world, dsn) as copy:
            return copy.settings.tables, copy.settings.add

    command("--add", "play-by-play")
    assert settings() == (None, ("play-by-play",))
    command("--sports", "mens-soccer")
    assert settings() == (None, ("play-by-play",))
    command("--tables", "teams,players")
    assert settings() == (("players", "teams"), ())
    assert query(dsn, "SELECT count(*) FROM magisterial.plays") == [(0,)]
    command("--tables", "all")
    assert settings() == (None, ())
    code, said = command("--add", "nothing-like-it")
    assert code == 1 and "Unknown tables: nothing-like-it" in said


def test_a_plan_counts_the_tables_a_column_brings_back(world, dsn, command):
    command("--skip-columns", "players.name")
    code, said = command("--skip-columns", "none", "--plan")
    assert code == 0 and "players" in said and "nothing to download" not in said and "teams" not in said


def test_verify_says_no_more_than_it_compared(dsn, command):
    command("--skip-columns", "players.name")
    said = command("verify")[1]
    assert "Only the stored checksums could be compared for players" in said
    assert "Every stored checksum matches" in command("verify", "--quick")[1]


@pytest.mark.parametrize("given, spoken", [("5m", "every 5 minutes"), ("1m", "every minute"), ("90s", "every 90 seconds"),
                                           ("1h", "every hour"), ("2h", "every 2 hours")])
def test_how_often_it_watches_reads_right(given, spoken):
    assert _cli._spoken(_cli._every(given)) == spoken


def test_watching_asks_for_the_tables_only_when_something_changed(world, dsn, monkeypatch, capsys):
    monkeypatch.setattr(_cli, "Magisterial", lambda **_: world)
    rounds = []

    def wait(_):
        rounds.append(list(world.asked))
        world.asked.clear()
        if len(rounds) == 3:
            world.now[("teams", MEN, ("D1",), "")][0]["name"] = "Renamed"
            world.publish()
        if len(rounds) == 5:
            raise KeyboardInterrupt

    monkeypatch.setattr(_cli.time, "sleep", wait)
    assert _cli.main(["sync", "--to", dsn, "--add", "play-by-play", "--watch"]) == 130
    assert rounds[1:] == [["changes"], ["changes"], ["changes", "tables"], ["changes"]]
    assert "Watching, every 5 minutes." in capsys.readouterr().err


def test_a_plan_loads_nothing(dsn, command):
    code, said = command("--plan")
    assert code == 0 and "players" in said
    assert query(dsn, "SELECT to_regnamespace('magisterial') IS NULL") == [(True,)]


def test_the_command_chooses_the_accounts_sports(world, command):
    world.included = 1
    code, said = command()
    assert code == 1 and "--sports" in said
    assert command("--sports", "mens-soccer")[0] == 0 and world.puts == [["mens-soccer"]]
    code, said = command("--sports", "womens-soccer")
    assert code == 1 and "--replace-sports" in said and len(world.puts) == 1
    assert command("--sports", "womens-soccer", "--replace-sports")[0] == 0 and world.chosen == ["womens-soccer"]


def test_a_used_up_month_stops_the_command_and_a_minute_does_not(capsys):
    from magisterial import RateLimitError

    _cli._waiting(httpx.Response(429, headers={"Retry-After": "20"}, request=httpx.Request("GET", "http://x")))
    assert "waiting 20 s" in capsys.readouterr().err
    with pytest.raises(RateLimitError):
        _cli._waiting(httpx.Response(429, headers={"Retry-After": "86400"}, json={}, request=httpx.Request("GET", "http://x")))
