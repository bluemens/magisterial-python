# Rankings: national team ranking releases (RPI, NET, NPI, coaches polls, ITA,
# Clippd, USCHO). One team's ranks over time are teams.rankings().

from __future__ import annotations

from typing import Awaitable, Callable, List, Optional

from .._pagination import AsyncPage, SyncPage
from ..types import (
    RankedTeam,
    RankingPage,
    RankingRelease,
    RankingReleasePage,
    RankingReleaseRead,
)


class RankingTeamsPage(SyncPage[RankedTeam]):
    """One page of :meth:`Rankings.get`: the ranked teams, and in ``releases``
    the release read in each division."""

    def __init__(
        self, parsed: RankingPage, fetch_next: Callable[[str], "RankingTeamsPage"]
    ) -> None:
        super().__init__(
            parsed.data, parsed.next_cursor, bool(parsed.has_more), fetch_next
        )
        self.releases: List[RankingReleaseRead] = parsed.releases


class AsyncRankingTeamsPage(AsyncPage[RankedTeam]):
    """Async counterpart of :class:`RankingTeamsPage`."""

    def __init__(
        self,
        parsed: RankingPage,
        fetch_next: Callable[[str], Awaitable["AsyncRankingTeamsPage"]],
    ) -> None:
        super().__init__(
            parsed.data, parsed.next_cursor, bool(parsed.has_more), fetch_next
        )
        self.releases: List[RankingReleaseRead] = parsed.releases

class Rankings:
    def __init__(self, client) -> None:
        self._client = client

    def get(
        self,
        *,
        sport: str,
        division: str,
        ranking_system: str,
        gender: Optional[str] = None,
        season: Optional[str] = None,
        release_date: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> RankingTeamsPage:
        """One release of a national team ranking, in rank order: the latest
        in each division, a `season`'s latest, or the one of `release_date`.
        `ranking_system` is e.g. 'RPI', 'NET', 'NPI', 'Coaches Poll', 'ITA',
        'Clippd' or 'USCHO Poll'; `list_releases` says which a sport has."""

        def fetch(c: Optional[str]) -> RankingTeamsPage:
            raw = self._client.request(
                "GET",
                "/v1/rankings",
                params={
                    "sport": sport,
                    "division": division,
                    "gender": gender,
                    "ranking_system": ranking_system,
                    "season": season,
                    "release_date": release_date,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = RankingPage.model_validate(raw)
            return RankingTeamsPage(parsed, fetch)

        return fetch(cursor)

    def list_releases(
        self,
        *,
        sport: str,
        division: str,
        gender: Optional[str] = None,
        ranking_system: Optional[str] = None,
        season: Optional[str] = None,
        is_final: Optional[bool] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> SyncPage[RankingRelease]:
        """The team ranking releases held in scope, newest first. Without
        `ranking_system` it lists every system."""

        def fetch(c: Optional[str]) -> SyncPage[RankingRelease]:
            raw = self._client.request(
                "GET",
                "/v1/rankings/releases",
                params={
                    "sport": sport,
                    "division": division,
                    "gender": gender,
                    "ranking_system": ranking_system,
                    "season": season,
                    "is_final": is_final,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = RankingReleasePage.model_validate(raw)
            return SyncPage(parsed.data, parsed.next_cursor, bool(parsed.has_more), fetch)

        return fetch(cursor)


class AsyncRankings:
    def __init__(self, client) -> None:
        self._client = client

    async def get(
        self,
        *,
        sport: str,
        division: str,
        ranking_system: str,
        gender: Optional[str] = None,
        season: Optional[str] = None,
        release_date: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> AsyncRankingTeamsPage:
        """One release of a national team ranking, in rank order: the latest
        in each division, a `season`'s latest, or the one of `release_date`.
        `ranking_system` is e.g. 'RPI', 'NET', 'NPI', 'Coaches Poll', 'ITA',
        'Clippd' or 'USCHO Poll'; `list_releases` says which a sport has."""

        async def fetch(c: Optional[str]) -> AsyncRankingTeamsPage:
            raw = await self._client.request(
                "GET",
                "/v1/rankings",
                params={
                    "sport": sport,
                    "division": division,
                    "gender": gender,
                    "ranking_system": ranking_system,
                    "season": season,
                    "release_date": release_date,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = RankingPage.model_validate(raw)
            return AsyncRankingTeamsPage(parsed, fetch)

        return await fetch(cursor)

    async def list_releases(
        self,
        *,
        sport: str,
        division: str,
        gender: Optional[str] = None,
        ranking_system: Optional[str] = None,
        season: Optional[str] = None,
        is_final: Optional[bool] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> AsyncPage[RankingRelease]:
        """The team ranking releases held in scope, newest first. Without
        `ranking_system` it lists every system."""

        async def fetch(c: Optional[str]) -> AsyncPage[RankingRelease]:
            raw = await self._client.request(
                "GET",
                "/v1/rankings/releases",
                params={
                    "sport": sport,
                    "division": division,
                    "gender": gender,
                    "ranking_system": ranking_system,
                    "season": season,
                    "is_final": is_final,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = RankingReleasePage.model_validate(raw)
            return AsyncPage(parsed.data, parsed.next_cursor, bool(parsed.has_more), fetch)

        return await fetch(cursor)
