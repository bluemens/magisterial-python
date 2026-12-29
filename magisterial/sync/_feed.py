# The dataset as rows and changes, wherever they are going. PostgresSync is
# built on this; use it yourself to write to another database.

from __future__ import annotations

import json
import os
import tempfile
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple, TypeVar

import httpx
import pyarrow.parquet as pq

from .._client import Magisterial
from .._exceptions import APIStatusError, MagisterialError

HASH, OP = "_hash", "_op"
# Files downloaded at once, ahead of the one being written.
DOWNLOADS = 4
_ATTEMPTS = 5
T = TypeVar("T")


class SyncError(MagisterialError):
    """Sync cannot go on; the message says why and what to do."""


class VersionExpired(SyncError):
    """The version you hold is too old for the change log, or is not one of
    this dataset. Compare the parts you hold with ``Feed.parts()`` again."""


class StaleLink(SyncError):
    """A file's link ran out, or the file was replaced. List the parts again."""


@dataclass(frozen=True)
class Table:
    name: str
    description: str
    columns: Tuple[Tuple[str, str], ...]
    key: Tuple[str, ...]
    scope: Optional[str]
    keep_deleted: bool
    opt_in: bool
    group: Optional[str]
    available: bool
    unavailable_reason: Optional[str]


@dataclass(frozen=True)
class Part:
    """One file of the dataset: a table's rows for some sports, divisions, a
    season and a month, as far as that table is divided."""

    id: int
    table: str
    sports: Tuple[str, ...]
    divisions: Tuple[str, ...]
    season: Optional[str]
    split: Optional[str]
    rows: int
    bytes: int
    checksum: int
    version: int
    url: Optional[str]

    @property
    def place(self) -> Tuple[Any, ...]:
        """What the part holds, whatever its id."""
        return (self.table, self.sports, self.divisions, self.season, self.split)


@dataclass(frozen=True)
class Change:
    """What one version did to one part. ``kind`` is 'delta' (the file holds
    only what changed), 'part' (the file is the whole part) or 'removed'."""

    version: int
    kind: str
    part: Part
    rows: int


@dataclass(frozen=True)
class Version:
    """Everything one version changed. Apply it as one."""

    version: int
    changes: Tuple[Change, ...]


def _part(raw: Any) -> Part:
    return Part(
        id=raw.id, table=raw.table, sports=tuple(raw.sports), divisions=tuple(raw.divisions), season=raw.season,
        split=raw.split, rows=raw.rows, bytes=raw.bytes, checksum=int(raw.checksum), version=raw.version, url=raw.url)


class Feed:
    """Read the dataset. ``sports``, ``divisions``, ``seasons`` and ``tables``
    narrow it; ``tables`` also takes the groups 'play-by-play' and 'results'.

    >>> feed = Feed(Magisterial(), sports=["mens-soccer"], tables=["teams", "games"])
    >>> version, parts = feed.parts()
    >>> for part in parts:
    ...     for row in feed.rows(part): ...
    >>> for step in feed.changes(after=version):
    ...     for change in step.changes:
    ...         for op, row in feed.operations(change): ...
    """

    def __init__(self, client: Magisterial, *, sports: Optional[Sequence[str]] = None,
                 divisions: Optional[Sequence[str]] = None, seasons: Optional[Sequence[str]] = None,
                 tables: Optional[Sequence[str]] = None, page_size: int = 200) -> None:
        self.client = client
        self.filters: Dict[str, Optional[str]] = {
            name: ",".join(values) if values else None
            for name, values in (("sports", sports), ("divisions", divisions), ("seasons", seasons),
                                 ("tables", tables))}
        self._page_size = page_size
        self._http = httpx.Client(timeout=httpx.Timeout(120.0, connect=20.0), follow_redirects=True)
        self._tables: Optional[Dict[str, Table]] = None
        # The newest version, as of the last call to parts() or changes().
        self.newest: Optional[int] = None

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "Feed":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    # -- what there is -----------------------------------------------------

    def tables(self) -> Dict[str, Table]:
        """Every published table by name."""
        if self._tables is None:
            self._tables = {
                t.name: Table(
                    name=t.name, description=t.description,
                    columns=tuple((c.name, getattr(c.type, "value", c.type)) for c in t.columns), key=tuple(t.key),
                    scope=t.scope, keep_deleted=t.keep_deleted, opt_in=t.opt_in, group=t.group,
                    available=t.available, unavailable_reason=getattr(t.unavailable_reason, "value", t.unavailable_reason))
                for t in self.client.sync.tables().data}
        return self._tables

    @property
    def listed(self) -> Optional[Dict[str, Table]]:
        """The tables if they were already asked for, without asking."""
        return self._tables

    def use_tables(self, tables: Optional[Dict[str, Table]]) -> None:
        """The listing another Feed read earlier, to spare the request."""
        self._tables = dict(tables) if tables is not None else None

    def refresh_tables(self) -> None:
        """Ask for the tables again next time: columns are added over time."""
        self._tables = None

    def parts(self, *, links: bool = True) -> Tuple[int, Iterator[Part]]:
        """(version, every part as of it). Keep the version: it is the first
        ``after`` for ``changes``."""
        size = self._page_size if links else 1000
        first = self.client.sync.snapshot(**self.filters, links=links, limit=size)
        self.newest = first.version

        def walk() -> Iterator[Part]:
            page = first
            while True:
                yield from (_part(p) for p in page.data)
                if not page.has_more:
                    return
                page = self.client.sync.snapshot(**self.filters, links=links, limit=size, cursor=page.next_cursor)

        return first.version, walk()

    def changes(self, after: int) -> Iterator[Version]:
        """The versions since ``after``, oldest first. When it ends you hold
        ``feed.newest``, whether or not anything matched your filters."""
        held: List[Change] = []
        cursor, first_version = None, after
        while True:
            try:
                page = self.client.sync.changes(after=after, **self.filters, limit=self._page_size, cursor=cursor)
            except APIStatusError as exc:
                if exc.error_code == "cursor_expired":
                    raise VersionExpired(str(exc)) from exc
                raise
            for raw in page.data:
                if held and held[-1].version != raw.version:
                    yield Version(held[-1].version, tuple(held))
                    held = []
                held.append(Change(raw.version, getattr(raw.kind, "value", raw.kind), _part(raw.part), raw.rows))
            if not page.has_more:
                if held:
                    yield Version(held[-1].version, tuple(held))
                # A version published while the pages were read is in the next call's.
                self.newest = page.version if cursor is None else first_version
                return
            if cursor is None:
                first_version = page.version
            cursor = page.next_cursor

    # -- files -------------------------------------------------------------

    def download(self, url: str, path: str) -> None:
        for attempt in range(_ATTEMPTS):
            try:
                with self._http.stream("GET", url) as response:
                    if response.status_code in (400, 401, 403, 404, 410):
                        raise StaleLink("A download link ran out before it was used.")
                    response.raise_for_status()
                    with open(path, "wb") as out:
                        for chunk in response.iter_bytes(1 << 20):
                            out.write(chunk)
                return
            except httpx.HTTPError as exc:
                if attempt == _ATTEMPTS - 1:
                    raise SyncError(f"A file could not be downloaded: {type(exc).__name__}") from exc
                time.sleep(2**attempt)

    def files(self, items: Iterable[T], part_of: Callable[[T], Part]) -> Iterator[Tuple[T, Optional[str]]]:
        """(item, path of its file) in order, downloading a few ahead. The file
        is deleted once the next one is asked for."""
        with tempfile.TemporaryDirectory(prefix="magisterial-sync-") as folder, \
                ThreadPoolExecutor(DOWNLOADS) as pool:
            waiting: deque = deque()

            def fetch(number: int, url: str) -> str:
                path = os.path.join(folder, f"{number}.parquet")
                self.download(url, path)
                return path

            source, number = iter(items), 0
            try:
                while True:
                    while len(waiting) < DOWNLOADS:
                        try:
                            item = next(source)
                        except StopIteration:
                            break
                        url = part_of(item).url
                        waiting.append((item, pool.submit(fetch, number, url) if url else None))
                        number += 1
                    if not waiting:
                        return
                    item, job = waiting.popleft()
                    path = job.result() if job else None
                    yield item, path
                    if path:
                        os.unlink(path)
            finally:
                for _, job in waiting:
                    if job:
                        job.cancel()

    def _read(self, part: Part) -> Iterator[Dict[str, Any]]:
        json_columns = [n for n, kind in self.tables()[part.table].columns if kind == "json"]
        for _, path in self.files([part], lambda p: p):
            if path is None:
                return
            with pq.ParquetFile(path) as file:
                for batch in file.iter_batches(batch_size=10_000):
                    for row in batch.to_pylist():
                        row.pop(HASH, None)
                        for name in json_columns:
                            if row.get(name) is not None:
                                row[name] = json.loads(row[name])
                        yield row

    def rows(self, part: Part) -> Iterator[Dict[str, Any]]:
        """The part's rows, as dicts."""
        return self._read(part)

    def operations(self, change: Change) -> Iterator[Tuple[str, Dict[str, Any]]]:
        """(op, row) for each row a change touches, removals first.

        For a table with a ``key``: 'upsert' (the row as it is now) or 'delete'
        (its key columns only). For one with a ``scope``: 'clear' (the scope's
        rows are gone) or 'replace' (one row of a scope whose rows are all
        replaced). A 'part' change yields its whole part as upserts or replaces;
        a 'removed' one yields nothing: drop what you hold of the part."""
        put = "upsert" if self.tables()[change.part.table].key else "replace"
        for row in self._read(change.part):
            yield row.pop(OP, put), row
