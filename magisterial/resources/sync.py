# magisterial Sync: the endpoints a copy of the dataset is loaded and kept current
# from. `magisterial sync` and magisterial.sync.Feed are built on these.

from __future__ import annotations

from typing import Optional, Sequence

from ..types import SyncChanges, SyncSnapshot, SyncSports, SyncTables


class Sync:
    def __init__(self, client) -> None:
        self._client = client

    def tables(self) -> SyncTables:
        """Every published table with its columns and key, and whether this
        key can sync it."""
        return SyncTables.model_validate(self._client.request("GET", "/v1/sync/tables"))

    def sports(self) -> SyncSports:
        """The sports this account syncs, and how many its plan includes."""
        return SyncSports.model_validate(self._client.request("GET", "/v1/sync/sports"))

    def set_sports(self, sports: Sequence[str]) -> SyncSports:
        """Choose the sports, e.g. `["mens-soccer"]`. Adding one while the plan
        has room is always possible; one can be replaced once a month."""
        return SyncSports.model_validate(
            self._client.request("PUT", "/v1/sync/sports", json={"sports": list(sports)}, retryable=True)
        )

    def snapshot(
        self,
        *,
        tables: Optional[str] = None,
        sports: Optional[str] = None,
        divisions: Optional[str] = None,
        seasons: Optional[str] = None,
        links: Optional[bool] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> SyncSnapshot:
        """One page of the files the dataset is made of now. Pass
        `next_cursor` as `cursor` for the next."""
        return SyncSnapshot.model_validate(
            self._client.request(
                "GET",
                "/v1/sync/snapshot",
                params={
                    "tables": tables, "sports": sports, "divisions": divisions, "seasons": seasons,
                    "links": links, "limit": limit, "cursor": cursor,
                },
            )
        )

    def changes(
        self,
        *,
        after: int,
        tables: Optional[str] = None,
        sports: Optional[str] = None,
        divisions: Optional[str] = None,
        seasons: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> SyncChanges:
        """One page of what changed since version `after`. `cursor_expired`
        (a 410) means the copy is too old: compare with `snapshot` again."""
        return SyncChanges.model_validate(
            self._client.request(
                "GET",
                "/v1/sync/changes",
                params={
                    "after": after,
                    "tables": tables, "sports": sports, "divisions": divisions, "seasons": seasons,
                    "limit": limit, "cursor": cursor,
                },
            )
        )


class AsyncSync:
    def __init__(self, client) -> None:
        self._client = client

    async def tables(self) -> SyncTables:
        """Every published table with its columns and key, and whether this
        key can sync it."""
        return SyncTables.model_validate(await self._client.request("GET", "/v1/sync/tables"))

    async def sports(self) -> SyncSports:
        """The sports this account syncs, and how many its plan includes."""
        return SyncSports.model_validate(await self._client.request("GET", "/v1/sync/sports"))

    async def set_sports(self, sports: Sequence[str]) -> SyncSports:
        """Choose the sports, e.g. `["mens-soccer"]`. Adding one while the plan
        has room is always possible; one can be replaced once a month."""
        return SyncSports.model_validate(
            await self._client.request("PUT", "/v1/sync/sports", json={"sports": list(sports)}, retryable=True)
        )

    async def snapshot(
        self,
        *,
        tables: Optional[str] = None,
        sports: Optional[str] = None,
        divisions: Optional[str] = None,
        seasons: Optional[str] = None,
        links: Optional[bool] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> SyncSnapshot:
        """One page of the files the dataset is made of now. Pass
        `next_cursor` as `cursor` for the next."""
        return SyncSnapshot.model_validate(
            await self._client.request(
                "GET",
                "/v1/sync/snapshot",
                params={
                    "tables": tables, "sports": sports, "divisions": divisions, "seasons": seasons,
                    "links": links, "limit": limit, "cursor": cursor,
                },
            )
        )

    async def changes(
        self,
        *,
        after: int,
        tables: Optional[str] = None,
        sports: Optional[str] = None,
        divisions: Optional[str] = None,
        seasons: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> SyncChanges:
        """One page of what changed since version `after`. `cursor_expired`
        (a 410) means the copy is too old: compare with `snapshot` again."""
        return SyncChanges.model_validate(
            await self._client.request(
                "GET",
                "/v1/sync/changes",
                params={
                    "after": after,
                    "tables": tables, "sports": sports, "divisions": divisions, "seasons": seasons,
                    "limit": limit, "cursor": cursor,
                },
            )
        )
