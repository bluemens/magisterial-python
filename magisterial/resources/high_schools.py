# High schools: the secondary-school registry behind `secondary_school` on
# players and commitments.

from __future__ import annotations

from typing import Optional

from .._pagination import AsyncPage, SyncPage
from ..types import HighSchool, HighSchoolPage


class HighSchools:
    def __init__(self, client) -> None:
        self._client = client

    def list(
        self,
        *,
        q: Optional[str] = None,
        state: Optional[str] = None,
        country: Optional[str] = None,
        nces_id: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> SyncPage[HighSchool]:
        """Secondary schools from NCES (public and private US schools) and
        Statistics Canada, alphabetical; closed schools stay. Map your records
        onto ours with `nces_id`, or type-ahead with `q` (narrow it with
        `state`). Pass a school's `id` to ``players.search(high_school_id=...)``
        or its `nces_id` to ``commitments.list(high_school_nces_id=...)``.
        `state`, `country` and `nces_id` take one value or several
        comma-separated."""

        def fetch(c: Optional[str]) -> SyncPage[HighSchool]:
            raw = self._client.request(
                "GET",
                "/v1/high-schools",
                params={
                    "q": q,
                    "state": state,
                    "country": country,
                    "nces_id": nces_id,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = HighSchoolPage.model_validate(raw)
            return SyncPage(parsed.data, parsed.next_cursor, parsed.has_more, fetch)

        return fetch(cursor)

    def get(self, high_school_id: int) -> HighSchool:
        """One secondary school, open or closed, by our id
        (`secondary_school.id`)."""
        return self._client.get_model(f"/v1/high-schools/{high_school_id}", HighSchool)


class AsyncHighSchools:
    def __init__(self, client) -> None:
        self._client = client

    async def list(
        self,
        *,
        q: Optional[str] = None,
        state: Optional[str] = None,
        country: Optional[str] = None,
        nces_id: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> AsyncPage[HighSchool]:
        """Secondary schools from NCES (public and private US schools) and
        Statistics Canada, alphabetical; closed schools stay. Map your records
        onto ours with `nces_id`, or type-ahead with `q` (narrow it with
        `state`). Pass a school's `id` to ``players.search(high_school_id=...)``
        or its `nces_id` to ``commitments.list(high_school_nces_id=...)``.
        `state`, `country` and `nces_id` take one value or several
        comma-separated."""

        async def fetch(c: Optional[str]) -> AsyncPage[HighSchool]:
            raw = await self._client.request(
                "GET",
                "/v1/high-schools",
                params={
                    "q": q,
                    "state": state,
                    "country": country,
                    "nces_id": nces_id,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = HighSchoolPage.model_validate(raw)
            return AsyncPage(parsed.data, parsed.next_cursor, parsed.has_more, fetch)

        return await fetch(cursor)

    async def get(self, high_school_id: int) -> HighSchool:
        """One secondary school, open or closed, by our id
        (`secondary_school.id`)."""
        return await self._client.get_model(
            f"/v1/high-schools/{high_school_id}", HighSchool
        )
