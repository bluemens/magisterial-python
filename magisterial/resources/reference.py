# Reference data: sports, divisions, conferences, filter catalog, coverage.

from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict, List, Optional

from .._pagination import AsyncPage, SyncPage
from ..types import (
    CompletenessRow,
    EligibilityRulesResponse,
    GameCompletenessPage,
    SportListResponse,
    SportWithoutGames,
    StringListResponse,
)


class GameCompletenessResults(SyncPage[CompletenessRow]):
    """One page of ``reference.game_completeness``: the rows, ``total_rows``
    across every page, the ``pending`` sport paths still being computed, and
    the sports asked for that have no games (``not_applicable``)."""

    def __init__(
        self,
        parsed: GameCompletenessPage,
        fetch_next: Callable[[str], "GameCompletenessResults"],
    ) -> None:
        super().__init__(
            parsed.data, parsed.next_cursor, bool(parsed.has_more), fetch_next
        )
        self.total_rows: int = parsed.total_rows
        self.pending: List[str] = parsed.pending or []
        self.not_applicable: List[SportWithoutGames] = parsed.not_applicable or []


class AsyncGameCompletenessResults(AsyncPage[CompletenessRow]):
    """One page of ``reference.game_completeness``: the rows, ``total_rows``
    across every page, the ``pending`` sport paths still being computed, and
    the sports asked for that have no games (``not_applicable``)."""

    def __init__(
        self,
        parsed: GameCompletenessPage,
        fetch_next: Callable[[str], Awaitable["AsyncGameCompletenessResults"]],
    ) -> None:
        super().__init__(
            parsed.data, parsed.next_cursor, bool(parsed.has_more), fetch_next
        )
        self.total_rows: int = parsed.total_rows
        self.pending: List[str] = parsed.pending or []
        self.not_applicable: List[SportWithoutGames] = parsed.not_applicable or []


class Reference:
    def __init__(self, client) -> None:
        self._client = client

    def sports(self) -> SportListResponse:
        """Supported sports and the genders each carries."""
        return self._client.get_model("/v1/sports", SportListResponse)

    def divisions(
        self, *, sport: Optional[str] = None, gender: Optional[str] = None
    ) -> StringListResponse:
        """Every public division value, e.g. D1, D1-FBS, NAIA, NJCAA-D1. With
        `sport` (and optionally `gender`), only the divisions valid for it."""
        return self._client.get_model(
            "/v1/divisions", StringListResponse, sport=sport, gender=gender
        )

    def conferences(
        self,
        *,
        sport: str,
        division: str,
        gender: Optional[str] = None,
        q: Optional[str] = None,
    ) -> StringListResponse:
        """Conferences present in one sport/division scope; `q` is a
        case-insensitive name contains."""
        return self._client.get_model(
            "/v1/conferences",
            StringListResponse,
            sport=sport,
            division=division,
            gender=gender,
            q=q,
        )

    def coverage(
        self,
        *,
        sport: Optional[str] = None,
        gender: Optional[str] = None,
        division: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Data-coverage matrix: per sport/division/season counts. `sport` and
        `division` (comma-separated for any of) and `gender` narrow it."""
        return self._client.request(
            "GET",
            "/v1/coverage",
            params={"sport": sport, "gender": gender, "division": division},
        )

    def filter_catalog(
        self, *, sport: Optional[str] = None, gender: Optional[str] = None
    ) -> Dict[str, Any]:
        """Queryable/sortable fields per sport (feeds players.search sort_by
        and alert filter DSLs). `gender` defaults to 'men' for a sport with
        both, so pass 'women' for the women's side."""
        return self._client.request(
            "GET",
            "/v1/filters/catalog",
            params={"sport": sport, "gender": gender},
        )


    def regions(
        self,
        *,
        sport: str,
        division: str,
        gender: Optional[str] = None,
    ) -> StringListResponse:
        """Regions teams in a sport/division scope are in (e.g. 'NJCAA Region IV'):
        valid values for the `region` filters."""
        return self._client.get_model(
            "/v1/regions",
            StringListResponse,
            sport=sport,
            division=division,
            gender=gender,
        )

    def eligibility_rules(self) -> EligibilityRulesResponse:
        """The rules every `eligibility` reading is made under, per governing body,
        with the source each was read from and the `rules_version`."""
        return self._client.get_model("/v1/eligibility/rules", EligibilityRulesResponse)

    def game_completeness(
        self,
        *,
        sport: Optional[str] = None,
        gender: Optional[str] = None,
        division: Optional[str] = None,
        season: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> GameCompletenessResults:
        """How complete the game data is, per sport, division and season: how
        many games are final, and how many finals have a score, a winner and a
        box score. Without `division` each season also has a row with
        ``division`` None that counts each game once."""

        def fetch(c: Optional[str]) -> GameCompletenessResults:
            raw = self._client.request(
                "GET",
                "/v1/coverage/completeness",
                params={
                    "sport": sport,
                    "gender": gender,
                    "division": division,
                    "season": season,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = GameCompletenessPage.model_validate(raw)
            return GameCompletenessResults(parsed, fetch)

        return fetch(cursor)


class AsyncReference:
    def __init__(self, client) -> None:
        self._client = client

    async def sports(self) -> SportListResponse:
        """Supported sports and the genders each carries."""
        return await self._client.get_model("/v1/sports", SportListResponse)

    async def divisions(
        self, *, sport: Optional[str] = None, gender: Optional[str] = None
    ) -> StringListResponse:
        """Every public division value, e.g. D1, D1-FBS, NAIA, NJCAA-D1. With
        `sport` (and optionally `gender`), only the divisions valid for it."""
        return await self._client.get_model(
            "/v1/divisions", StringListResponse, sport=sport, gender=gender
        )

    async def conferences(
        self,
        *,
        sport: str,
        division: str,
        gender: Optional[str] = None,
        q: Optional[str] = None,
    ) -> StringListResponse:
        """Conferences present in one sport/division scope; `q` is a
        case-insensitive name contains."""
        return await self._client.get_model(
            "/v1/conferences",
            StringListResponse,
            sport=sport,
            division=division,
            gender=gender,
            q=q,
        )

    async def coverage(
        self,
        *,
        sport: Optional[str] = None,
        gender: Optional[str] = None,
        division: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Data-coverage matrix: per sport/division/season counts. `sport` and
        `division` (comma-separated for any of) and `gender` narrow it."""
        return await self._client.request(
            "GET",
            "/v1/coverage",
            params={"sport": sport, "gender": gender, "division": division},
        )

    async def filter_catalog(
        self, *, sport: Optional[str] = None, gender: Optional[str] = None
    ) -> Dict[str, Any]:
        """Queryable/sortable fields per sport (feeds players.search sort_by
        and alert filter DSLs). `gender` defaults to 'men' for a sport with
        both, so pass 'women' for the women's side."""
        return await self._client.request(
            "GET",
            "/v1/filters/catalog",
            params={"sport": sport, "gender": gender},
        )

    async def regions(
        self,
        *,
        sport: str,
        division: str,
        gender: Optional[str] = None,
    ) -> StringListResponse:
        """Regions teams in a sport/division scope are in (e.g. 'NJCAA Region IV'):
        valid values for the `region` filters."""
        return await self._client.get_model(
            "/v1/regions",
            StringListResponse,
            sport=sport,
            division=division,
            gender=gender,
        )

    async def eligibility_rules(self) -> EligibilityRulesResponse:
        """The rules every `eligibility` reading is made under, per governing body,
        with the source each was read from and the `rules_version`."""
        return await self._client.get_model("/v1/eligibility/rules", EligibilityRulesResponse)

    async def game_completeness(
        self,
        *,
        sport: Optional[str] = None,
        gender: Optional[str] = None,
        division: Optional[str] = None,
        season: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> AsyncGameCompletenessResults:
        """How complete the game data is, per sport, division and season: how
        many games are final, and how many finals have a score, a winner and a
        box score. Without `division` each season also has a row with
        ``division`` None that counts each game once."""

        async def fetch(c: Optional[str]) -> AsyncGameCompletenessResults:
            raw = await self._client.request(
                "GET",
                "/v1/coverage/completeness",
                params={
                    "sport": sport,
                    "gender": gender,
                    "division": division,
                    "season": season,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = GameCompletenessPage.model_validate(raw)
            return AsyncGameCompletenessResults(parsed, fetch)

        return await fetch(cursor)
