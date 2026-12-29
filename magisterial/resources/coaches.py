# Coaches: one coach's career, and the coaching-staff change feed, for keeping
# a coach directory in sync without a request per team.

from __future__ import annotations

from datetime import datetime
from typing import Awaitable, Callable, Optional, Union

from .._pagination import AsyncPage, SyncPage
from ..types import CoachChangePage, CoachDetail, CoachStaffChange


class CoachChangesPage(SyncPage[CoachStaffChange]):
    """One page of :meth:`Coaches.changes`. Besides the entries it carries
    ``checkpoint`` (pass the last page's as ``since`` on your next poll) and
    whether contact fields were included."""

    def __init__(
        self,
        parsed: CoachChangePage,
        fetch_next: Callable[[str], "CoachChangesPage"],
    ) -> None:
        super().__init__(
            parsed.data, parsed.next_cursor, bool(parsed.has_more), fetch_next
        )
        self.checkpoint: Optional[datetime] = parsed.checkpoint
        self.contacts_included: bool = bool(parsed.contacts_included)
        self.contacts_unavailable_reason: Optional[str] = (
            parsed.contacts_unavailable_reason
        )


class AsyncCoachChangesPage(AsyncPage[CoachStaffChange]):
    """Async counterpart of :class:`CoachChangesPage`."""

    def __init__(
        self,
        parsed: CoachChangePage,
        fetch_next: Callable[[str], Awaitable["AsyncCoachChangesPage"]],
    ) -> None:
        super().__init__(
            parsed.data, parsed.next_cursor, bool(parsed.has_more), fetch_next
        )
        self.checkpoint: Optional[datetime] = parsed.checkpoint
        self.contacts_included: bool = bool(parsed.contacts_included)
        self.contacts_unavailable_reason: Optional[str] = (
            parsed.contacts_unavailable_reason
        )


def _since_param(since: Union[str, datetime, None]) -> Optional[str]:
    # A page's `checkpoint` parses to a datetime; send it back as ISO 8601.
    if isinstance(since, datetime):
        return since.isoformat()
    return since


def _changes_params(
    sport: str,
    division: str,
    gender: Optional[str],
    since: Union[str, datetime, None],
    school_id: Optional[str],
    country: Optional[str],
    state: Optional[str],
    staff_category: Optional[str],
    limit: Optional[int],
    cursor: Optional[str],
) -> dict:
    return {
        "sport": sport,
        "division": division,
        "gender": gender,
        "since": _since_param(since),
        "school_id": school_id,
        "country": country,
        "state": state,
        "staff_category": staff_category,
        "limit": limit,
        "cursor": cursor,
    }


class Coaches:
    def __init__(self, client) -> None:
        self._client = client

    def changes(
        self,
        *,
        sport: str,
        division: str,
        gender: Optional[str] = None,
        since: Union[str, datetime, None] = None,
        school_id: Optional[str] = None,
        country: Optional[str] = None,
        state: Optional[str] = None,
        staff_category: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> CoachChangesPage:
        """The coaching staffs of a sport and division scope as a change log.

        Each entry is one program: ``team`` as GET /v1/teams lists it (with
        ``school`` and ``status``) and its ``staff`` for the latest season
        held, with ``season``, ``coverage`` and ``freshness``.

        Initial load: omit ``since`` and read every page. Then poll with
        ``since`` set to the last page's ``checkpoint`` (inclusive, so the
        entry carrying it can come back once more); never your own clock.
        Apply each entry by ``team.id``: replace the staff you hold, and
        remove them from an active directory when ``team.status`` is
        'discontinued'. ``staff_category`` narrows each entry's ``staff``,
        not which programs are listed. ``email`` and ``phone`` follow the
        same access as ``teams.coaches``; ``contacts_unavailable_reason``
        says why they were withheld.

        A teams or coaches export's ``changes_checkpoint`` is the ``since``
        that picks up where the export's file ends."""

        def fetch(c: Optional[str]) -> CoachChangesPage:
            raw = self._client.request(
                "GET",
                "/v1/coaches/changes",
                params=_changes_params(
                    sport, division, gender, since, school_id, country,
                    state, staff_category, limit, c,
                ),
            )
            return CoachChangesPage(CoachChangePage.model_validate(raw), fetch)

        return fetch(cursor)

    def get(
        self,
        coach_id: int,
        *,
        sport: Optional[str] = None,
        division: Optional[str] = None,
        gender: Optional[str] = None,
        on_behalf_of: Optional[int] = None,
    ) -> CoachDetail:
        """One coach: identity, current job and whole career, across every
        sport and division, with ``playing_career`` when they also played.

        `sport`, `gender` and `division` are optional: left out, they are
        those of the coach's most recent job. ``coach.email`` and
        ``coach.phone`` follow the same access as ``teams.coaches``."""
        return self._client.get_model(
            f"/v1/coaches/{coach_id}",
            CoachDetail,
            sport=sport,
            division=division,
            gender=gender,
            on_behalf_of=on_behalf_of,
        )


class AsyncCoaches:
    def __init__(self, client) -> None:
        self._client = client

    async def changes(
        self,
        *,
        sport: str,
        division: str,
        gender: Optional[str] = None,
        since: Union[str, datetime, None] = None,
        school_id: Optional[str] = None,
        country: Optional[str] = None,
        state: Optional[str] = None,
        staff_category: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> AsyncCoachChangesPage:
        """The coaching staffs of a sport and division scope as a change log.

        Each entry is one program: ``team`` as GET /v1/teams lists it (with
        ``school`` and ``status``) and its ``staff`` for the latest season
        held, with ``season``, ``coverage`` and ``freshness``.

        Initial load: omit ``since`` and read every page. Then poll with
        ``since`` set to the last page's ``checkpoint`` (inclusive, so the
        entry carrying it can come back once more); never your own clock.
        Apply each entry by ``team.id``: replace the staff you hold, and
        remove them from an active directory when ``team.status`` is
        'discontinued'. ``staff_category`` narrows each entry's ``staff``,
        not which programs are listed. ``email`` and ``phone`` follow the
        same access as ``teams.coaches``; ``contacts_unavailable_reason``
        says why they were withheld.

        A teams or coaches export's ``changes_checkpoint`` is the ``since``
        that picks up where the export's file ends."""

        async def fetch(c: Optional[str]) -> AsyncCoachChangesPage:
            raw = await self._client.request(
                "GET",
                "/v1/coaches/changes",
                params=_changes_params(
                    sport, division, gender, since, school_id, country,
                    state, staff_category, limit, c,
                ),
            )
            return AsyncCoachChangesPage(
                CoachChangePage.model_validate(raw), fetch
            )

        return await fetch(cursor)

    async def get(
        self,
        coach_id: int,
        *,
        sport: Optional[str] = None,
        division: Optional[str] = None,
        gender: Optional[str] = None,
        on_behalf_of: Optional[int] = None,
    ) -> CoachDetail:
        """One coach: identity, current job and whole career, across every
        sport and division, with ``playing_career`` when they also played.

        `sport`, `gender` and `division` are optional: left out, they are
        those of the coach's most recent job. ``coach.email`` and
        ``coach.phone`` follow the same access as ``teams.coaches``."""
        return await self._client.get_model(
            f"/v1/coaches/{coach_id}",
            CoachDetail,
            sport=sport,
            division=division,
            gender=gender,
            on_behalf_of=on_behalf_of,
        )
