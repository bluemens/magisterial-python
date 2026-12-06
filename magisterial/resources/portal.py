# Transfer portal feed (usage-billed per request).

from __future__ import annotations

from datetime import datetime
from typing import Optional, Union

from .._pagination import AsyncPage, SyncPage
from ..types import PortalEntry, PortalPage


def _since_str(since: Union[str, datetime, None]) -> Optional[str]:
    return since.isoformat() if isinstance(since, datetime) else since


class Portal:
    def __init__(self, client) -> None:
        self._client = client

    def list(
        self,
        *,
        sport: str,
        division: str,
        gender: Optional[str] = None,
        status: Optional[str] = None,
        since: Union[str, datetime, None] = None,
        until: Union[str, datetime, None] = None,
        status_not: Optional[str] = None,
        year: Optional[str] = None,
        q: Optional[str] = None,
        team: Optional[str] = None,
        team_not: Optional[str] = None,
        conference: Optional[str] = None,
        conference_not: Optional[str] = None,
        is_grad_transfer: Optional[bool] = None,
        designated_student_athlete: Optional[bool] = None,
        player_id: Optional[str] = None,
        has_player: Optional[bool] = None,
        initiated_date_min: Optional[str] = None,
        initiated_date_max: Optional[str] = None,
        sort_by: Optional[str] = None,
        sort_order: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> SyncPage[PortalEntry]:
        """Live portal entries, newest first. Usage-billed per request —
        prefer ``since`` for incremental polling over re-reading full pages.
        ``contacts`` is populated only on PRO/MAX plans for the sport.

        ``since``/``until`` bound the time an entry was first seen (a
        ``datetime`` or an ISO 8601 string). Filter by portal cycle
        (``year``), athlete name (``q``), the school or conference left,
        graduate or designated-student-athlete transfers, matched roster
        player, and portal entry date. ``sort_by``: 'first_seen_at' (default)
        | 'initiated_date' | 'last_seen_at'."""
        since_value = _since_str(since)
        until_value = _since_str(until)

        def fetch(c: Optional[str]) -> SyncPage[PortalEntry]:
            raw = self._client.request(
                "GET",
                "/v1/portal",
                params={
                    "sport": sport,
                    "division": division,
                    "gender": gender,
                    "status": status,
                    "since": since_value,
                    "until": until_value,
                    "status_not": status_not,
                    "year": year,
                    "q": q,
                    "team": team,
                    "team_not": team_not,
                    "conference": conference,
                    "conference_not": conference_not,
                    "is_grad_transfer": is_grad_transfer,
                    "designated_student_athlete": designated_student_athlete,
                    "player_id": player_id,
                    "has_player": has_player,
                    "initiated_date_min": initiated_date_min,
                    "initiated_date_max": initiated_date_max,
                    "sort_by": sort_by,
                    "sort_order": sort_order,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = PortalPage.model_validate(raw)
            return SyncPage(parsed.data, parsed.next_cursor, parsed.has_more, fetch)

        return fetch(cursor)


class AsyncPortal:
    def __init__(self, client) -> None:
        self._client = client

    async def list(
        self,
        *,
        sport: str,
        division: str,
        gender: Optional[str] = None,
        status: Optional[str] = None,
        since: Union[str, datetime, None] = None,
        until: Union[str, datetime, None] = None,
        status_not: Optional[str] = None,
        year: Optional[str] = None,
        q: Optional[str] = None,
        team: Optional[str] = None,
        team_not: Optional[str] = None,
        conference: Optional[str] = None,
        conference_not: Optional[str] = None,
        is_grad_transfer: Optional[bool] = None,
        designated_student_athlete: Optional[bool] = None,
        player_id: Optional[str] = None,
        has_player: Optional[bool] = None,
        initiated_date_min: Optional[str] = None,
        initiated_date_max: Optional[str] = None,
        sort_by: Optional[str] = None,
        sort_order: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> AsyncPage[PortalEntry]:
        """Live portal entries, newest first. Usage-billed per request —
        prefer ``since`` for incremental polling over re-reading full pages.
        ``contacts`` is populated only on PRO/MAX plans for the sport.

        ``since``/``until`` bound the time an entry was first seen (a
        ``datetime`` or an ISO 8601 string). Filter by portal cycle
        (``year``), athlete name (``q``), the school or conference left,
        graduate or designated-student-athlete transfers, matched roster
        player, and portal entry date. ``sort_by``: 'first_seen_at' (default)
        | 'initiated_date' | 'last_seen_at'."""
        since_value = _since_str(since)
        until_value = _since_str(until)

        async def fetch(c: Optional[str]) -> AsyncPage[PortalEntry]:
            raw = await self._client.request(
                "GET",
                "/v1/portal",
                params={
                    "sport": sport,
                    "division": division,
                    "gender": gender,
                    "status": status,
                    "since": since_value,
                    "until": until_value,
                    "status_not": status_not,
                    "year": year,
                    "q": q,
                    "team": team,
                    "team_not": team_not,
                    "conference": conference,
                    "conference_not": conference_not,
                    "is_grad_transfer": is_grad_transfer,
                    "designated_student_athlete": designated_student_athlete,
                    "player_id": player_id,
                    "has_player": has_player,
                    "initiated_date_min": initiated_date_min,
                    "initiated_date_max": initiated_date_max,
                    "sort_by": sort_by,
                    "sort_order": sort_order,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = PortalPage.model_validate(raw)
            return AsyncPage(parsed.data, parsed.next_cursor, parsed.has_more, fetch)

        return await fetch(cursor)
