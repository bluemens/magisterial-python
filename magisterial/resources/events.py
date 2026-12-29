# Events: the change log of everything the API publishes, the same events a
# webhook delivers.

from __future__ import annotations

from typing import Optional

from .._pagination import AsyncPage, SyncPage
from ..types import EventEntry, EventPage

class Events:
    def __init__(self, client) -> None:
        self._client = client

    def list(
        self,
        *,
        after: Optional[str] = None,
        types: Optional[str] = None,
        sport: Optional[str] = None,
        gender: Optional[str] = None,
        division: Optional[str] = None,
        team_id: Optional[str] = None,
        person_id: Optional[int] = None,
        limit: Optional[int] = None,
        wait: Optional[int] = None,
    ) -> SyncPage[EventEntry]:
        """The change log, oldest event first. An entry's `id` and `data` are
        what the webhook for it delivers.

        To follow the log, read every page, keep the last page's
        ``next_cursor`` (it is set even when ``has_more`` is false) and send
        it as `after` on the next poll. Events are kept 180 days; an older
        cursor is a 410 `cursor_expired`.

        `types` takes exact types ('commitment.updated') or a family
        ('player_movement.*'), comma-separated. `wait` (0 to 30 seconds) holds
        the request open until a matching event is recorded; the client's
        timeout is extended by it."""

        def fetch(c: Optional[str]) -> SyncPage[EventEntry]:
            raw = self._client.request(
                "GET",
                "/v1/events",
                params={
                    "after": c,
                    "types": types,
                    "sport": sport,
                    "gender": gender,
                    "division": division,
                    "team_id": team_id,
                    "person_id": person_id,
                    "limit": limit,
                    "wait": wait,
                },
                timeout=self._client._config.timeout + wait if wait else None,
            )
            parsed = EventPage.model_validate(raw)
            return SyncPage(parsed.data, parsed.next_cursor, bool(parsed.has_more), fetch)

        return fetch(after)

    def get(self, event_id: str) -> EventEntry:
        """One event by its id (the webhook's event id)."""
        return self._client.get_model(f"/v1/events/{event_id}", EventEntry)


class AsyncEvents:
    def __init__(self, client) -> None:
        self._client = client

    async def list(
        self,
        *,
        after: Optional[str] = None,
        types: Optional[str] = None,
        sport: Optional[str] = None,
        gender: Optional[str] = None,
        division: Optional[str] = None,
        team_id: Optional[str] = None,
        person_id: Optional[int] = None,
        limit: Optional[int] = None,
        wait: Optional[int] = None,
    ) -> AsyncPage[EventEntry]:
        """The change log, oldest event first. An entry's `id` and `data` are
        what the webhook for it delivers.

        To follow the log, read every page, keep the last page's
        ``next_cursor`` (it is set even when ``has_more`` is false) and send
        it as `after` on the next poll. Events are kept 180 days; an older
        cursor is a 410 `cursor_expired`.

        `types` takes exact types ('commitment.updated') or a family
        ('player_movement.*'), comma-separated. `wait` (0 to 30 seconds) holds
        the request open until a matching event is recorded; the client's
        timeout is extended by it."""

        async def fetch(c: Optional[str]) -> AsyncPage[EventEntry]:
            raw = await self._client.request(
                "GET",
                "/v1/events",
                params={
                    "after": c,
                    "types": types,
                    "sport": sport,
                    "gender": gender,
                    "division": division,
                    "team_id": team_id,
                    "person_id": person_id,
                    "limit": limit,
                    "wait": wait,
                },
                timeout=self._client._config.timeout + wait if wait else None,
            )
            parsed = EventPage.model_validate(raw)
            return AsyncPage(parsed.data, parsed.next_cursor, bool(parsed.has_more), fetch)

        return await fetch(after)

    async def get(self, event_id: str) -> EventEntry:
        """One event by its id (the webhook's event id)."""
        return await self._client.get_model(f"/v1/events/{event_id}", EventEntry)
