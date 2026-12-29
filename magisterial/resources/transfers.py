# Transfers: every recorded school change, the bulk form of
# persons.transfers(person_id).

from __future__ import annotations

from datetime import datetime
from typing import Optional, Union

from .._pagination import AsyncPage, SyncPage
from ..types import TransferFeedRecord, TransferPage


def _iso(value: Union[str, datetime, None]) -> Optional[str]:
    return value.isoformat() if isinstance(value, datetime) else value


class Transfers:
    def __init__(self, client) -> None:
        self._client = client

    def list(
        self,
        *,
        sport_path: Optional[str] = None,
        sport: Optional[str] = None,
        gender: Optional[str] = None,
        division: Optional[str] = None,
        season: Optional[str] = None,
        since: Union[str, datetime, None] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> SyncPage[TransferFeedRecord]:
        """Every recorded school change across the platform, newest recorded
        first: one edge per move with both schools' team, school, division and
        conference, and the `person_id` behind ``persons.get``. No scope
        required. Scope it by `sport` (both genders unless `gender` is given) or
        by `sport_path`; `division` matches either school; `season` is the first
        season at the destination. A transfer is not edited once recorded, so
        poll with `since` (inclusive, on `created_at`; a ``datetime`` or ISO
        string) and drop ids you already hold."""
        since_value = _iso(since)

        def fetch(c: Optional[str]) -> SyncPage[TransferFeedRecord]:
            raw = self._client.request(
                "GET",
                "/v1/transfers",
                params={
                    "sport_path": sport_path,
                    "sport": sport,
                    "gender": gender,
                    "division": division,
                    "season": season,
                    "since": since_value,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = TransferPage.model_validate(raw)
            return SyncPage(parsed.data, parsed.next_cursor, parsed.has_more, fetch)

        return fetch(cursor)


class AsyncTransfers:
    def __init__(self, client) -> None:
        self._client = client

    async def list(
        self,
        *,
        sport_path: Optional[str] = None,
        sport: Optional[str] = None,
        gender: Optional[str] = None,
        division: Optional[str] = None,
        season: Optional[str] = None,
        since: Union[str, datetime, None] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> AsyncPage[TransferFeedRecord]:
        """Every recorded school change across the platform, newest recorded
        first: one edge per move with both schools' team, school, division and
        conference, and the `person_id` behind ``persons.get``. No scope
        required. Scope it by `sport` (both genders unless `gender` is given) or
        by `sport_path`; `division` matches either school; `season` is the first
        season at the destination. A transfer is not edited once recorded, so
        poll with `since` (inclusive, on `created_at`; a ``datetime`` or ISO
        string) and drop ids you already hold."""
        since_value = _iso(since)

        async def fetch(c: Optional[str]) -> AsyncPage[TransferFeedRecord]:
            raw = await self._client.request(
                "GET",
                "/v1/transfers",
                params={
                    "sport_path": sport_path,
                    "sport": sport,
                    "gender": gender,
                    "division": division,
                    "season": season,
                    "since": since_value,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = TransferPage.model_validate(raw)
            return AsyncPage(parsed.data, parsed.next_cursor, parsed.has_more, fetch)

        return await fetch(cursor)
