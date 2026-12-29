# Teams: list, profile, roster.

from __future__ import annotations

from datetime import datetime
from typing import Any, Awaitable, Callable, Optional

from .._pagination import AsyncPage, SyncPage
from ..types import (
    FreshnessInfo,
    RosterEntry,
    RosterPage,
    TeamCoachesResponse,
    TeamDetail,
    TeamPage,
    TeamPostseasonResponse,
    TeamRankingsResponse,
    TeamSummary,
)


def _roster_page_fields(page: Any, parsed: RosterPage) -> None:
    # What the listing is, beside its entries.
    page.season_label = parsed.season_label
    page.coverage = parsed.coverage
    page.freshness = parsed.freshness
    page.basis = parsed.basis
    page.latest_season = parsed.latest_season
    page.latest_season_count = parsed.latest_season_count
    page.unidentified_count = parsed.unidentified_count
    page.listed_at = parsed.listed_at


class TeamRosterPage(SyncPage[RosterEntry]):
    """One page of a team's roster. Besides the entries it carries ``basis``
    ('listed': the athletes the roster source lists now; 'season': everyone
    on the team at any point of the season), ``coverage`` (why the page is
    populated or empty), ``freshness``, ``listed_at``, ``latest_season``,
    ``latest_season_count`` and ``unidentified_count``."""

    season_label: Optional[str]
    coverage: Optional[str]
    freshness: Optional[FreshnessInfo]
    basis: Optional[str]
    latest_season: Optional[str]
    latest_season_count: Optional[int]
    unidentified_count: Optional[int]
    listed_at: Optional[datetime]

    def __init__(self, parsed: RosterPage, fetch_next: Callable[[str], "TeamRosterPage"]) -> None:
        super().__init__(
            parsed.data,
            parsed.next_cursor,
            bool(parsed.has_more),
            fetch_next,
            season=parsed.season,
            program_status=parsed.program_status,
        )
        _roster_page_fields(self, parsed)


class AsyncTeamRosterPage(AsyncPage[RosterEntry]):
    """One page of a team's roster. Besides the entries it carries ``basis``
    ('listed': the athletes the roster source lists now; 'season': everyone
    on the team at any point of the season), ``coverage`` (why the page is
    populated or empty), ``freshness``, ``listed_at``, ``latest_season``,
    ``latest_season_count`` and ``unidentified_count``."""

    season_label: Optional[str]
    coverage: Optional[str]
    freshness: Optional[FreshnessInfo]
    basis: Optional[str]
    latest_season: Optional[str]
    latest_season_count: Optional[int]
    unidentified_count: Optional[int]
    listed_at: Optional[datetime]

    def __init__(self, parsed: RosterPage, fetch_next: Callable[[str], Awaitable["AsyncTeamRosterPage"]]) -> None:
        super().__init__(
            parsed.data,
            parsed.next_cursor,
            bool(parsed.has_more),
            fetch_next,
            season=parsed.season,
            program_status=parsed.program_status,
        )
        _roster_page_fields(self, parsed)


class Teams:
    def __init__(self, client) -> None:
        self._client = client

    def list(
        self,
        *,
        sport: str,
        division: str,
        gender: Optional[str] = None,
        conference: Optional[str] = None,
        school: Optional[str] = None,
        school_id: Optional[str] = None,
        id: Optional[str] = None,
        name: Optional[str] = None,
        q: Optional[str] = None,
        ipeds_unitid: Optional[int] = None,
        region: Optional[str] = None,
        region_not: Optional[str] = None,
        country: Optional[str] = None,
        country_not: Optional[str] = None,
        state: Optional[str] = None,
        state_not: Optional[str] = None,
        city: Optional[str] = None,
        status: Optional[str] = None,
        roster_changed_since: Optional[str] = None,
        coaches_changed_since: Optional[str] = None,
        conference_not: Optional[str] = None,
        control: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> SyncPage[TeamSummary]:
        """Teams in a sport/division scope, alphabetical. `ipeds_unitid`
        filters to the school with that federal IPEDS UNITID."""

        def fetch(c: Optional[str]) -> SyncPage[TeamSummary]:
            raw = self._client.request(
                "GET",
                "/v1/teams",
                params={
                    "sport": sport,
                    "division": division,
                    "gender": gender,
                    "conference": conference,
                    "school": school, "school_id": school_id, "id": id, "name": name, "q": q,
                    "ipeds_unitid": ipeds_unitid,
                    "region": region,
                    "region_not": region_not,
                    "country": country,
                    "country_not": country_not,
                    "state": state,
                    "state_not": state_not,
                    "city": city,
                    "status": status,
                    "roster_changed_since": roster_changed_since,
                    "coaches_changed_since": coaches_changed_since,
                    "conference_not": conference_not,
                    "control": control,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = TeamPage.model_validate(raw)
            return SyncPage(parsed.data, parsed.next_cursor, parsed.has_more, fetch,
                            school_resolutions=parsed.school_resolutions)

        return fetch(cursor)

    def get(
        self,
        team_id: int,
        *,
        sport: Optional[str] = None,
        division: Optional[str] = None,
        gender: Optional[str] = None,
    ) -> TeamDetail:
        """One team plus its per-season records.

        `sport`, `gender` and `division` are optional: left out, they are the
        record's own. Given, a record outside them is a 404 that names the
        scope it is in."""
        return self._client.get_model(
            f"/v1/teams/{team_id}",
            TeamDetail,
            sport=sport,
            division=division,
            gender=gender,
        )

    def roster(
        self,
        team_id: int,
        *,
        sport: Optional[str] = None,
        division: Optional[str] = None,
        gender: Optional[str] = None,
        season: Optional[str] = None,
        class_level: Optional[str] = None,
        class_level_not: Optional[str] = None,
        class_redshirt: Optional[bool] = None,
        seasons_remaining_min: Optional[int] = None,
        eligibility_confidence: Optional[str] = None,
        q: Optional[str] = None,
        position: Optional[str] = None,
        position_not: Optional[str] = None,
        class_year: Optional[str] = None,
        class_year_not: Optional[str] = None,
        jersey_number: Optional[str] = None,
        home_state: Optional[str] = None,
        home_country: Optional[str] = None,
        is_verified: Optional[bool] = None,
        membership_source: Optional[str] = None,
        include_departed: Optional[bool] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> TeamRosterPage:
        """A team's roster for a season (identity fields only). Narrow it by
        name (`q`), position, class, jersey number, home state or country,
        claimed profiles (`is_verified`) and `membership_source` ('roster' or
        'box_score').

        The current roster holds only the athletes its source lists now; pass
        `include_departed=True` for everyone who was on the team at any point
        of the season. The page's `basis` says which of the two it is."""

        def fetch(c: Optional[str]) -> TeamRosterPage:
            raw = self._client.request(
                "GET",
                f"/v1/teams/{team_id}/roster",
                params={
                    "sport": sport,
                    "division": division,
                    "gender": gender,
                    "season": season,
                    "class_level": class_level,
                    "class_level_not": class_level_not,
                    "class_redshirt": class_redshirt,
                    "seasons_remaining_min": seasons_remaining_min,
                    "eligibility_confidence": eligibility_confidence,
                    "q": q,
                    "position": position,
                    "position_not": position_not,
                    "class_year": class_year,
                    "class_year_not": class_year_not,
                    "jersey_number": jersey_number,
                    "home_state": home_state,
                    "home_country": home_country,
                    "is_verified": is_verified,
                    "membership_source": membership_source,
                    "include_departed": include_departed,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = RosterPage.model_validate(raw)
            return TeamRosterPage(parsed, fetch)

        return fetch(cursor)

    def coaches(
        self,
        team_id: int,
        *,
        sport: Optional[str] = None,
        division: Optional[str] = None,
        gender: Optional[str] = None,
        season: Optional[str] = None,
        q: Optional[str] = None,
        role: Optional[str] = None,
        is_head_coach: Optional[bool] = None,
        staff_category: Optional[str] = None,
        on_behalf_of: Optional[int] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> TeamCoachesResponse:
        """A team's coaching staff for a season (defaults to the most recent
        season on record). `q` matches the coach's name and `role` the title
        (both contain, case-insensitive); `is_head_coach` splits head coaches
        from the rest; `staff_category` (comma-separated: coach,
        program_staff, support_staff, not_staff, unclassified, unknown) keeps
        only those staff kinds, e.g. 'coach' for coaches only.

        The whole staff comes back in one response unless `limit` is given;
        then pass `next_cursor` as `cursor` for the rest.

        `on_behalf_of` (Enterprise): player id of a managed athlete who has
        authorized your account. Contact fields are then evaluated against
        that athlete's verified claim, audited, and billed at the delegated
        coach-contact rate."""
        return self._client.get_model(
            f"/v1/teams/{team_id}/coaches",
            TeamCoachesResponse,
            sport=sport,
            division=division,
            gender=gender,
            season=season,
            q=q,
            role=role,
            is_head_coach=is_head_coach,
            staff_category=staff_category,
            on_behalf_of=on_behalf_of,
            limit=limit,
            cursor=cursor,
        )


    def postseason(
        self,
        team_id: int,
        *,
        sport: Optional[str] = None,
        division: Optional[str] = None,
        gender: Optional[str] = None,
        season: Optional[str] = None,
        kind: Optional[str] = None,
    ) -> TeamPostseasonResponse:
        """What a team won and how far it went, season by season: national
        tournaments, bowl games, and conference titles."""
        return self._client.get_model(
            f"/v1/teams/{team_id}/postseason",
            TeamPostseasonResponse,
            sport=sport,
            division=division,
            gender=gender,
            season=season,
            kind=kind,
        )

    def rankings(
        self,
        team_id: int,
        *,
        sport: Optional[str] = None,
        division: Optional[str] = None,
        gender: Optional[str] = None,
        season: Optional[str] = None,
        ranking_system: Optional[str] = None,
    ) -> TeamRankingsResponse:
        """Where a team stands, or finished, in each national ranking, season by
        season (RPI, NET, NPI, coaches polls, ITA, Clippd, USCHO)."""
        return self._client.get_model(
            f"/v1/teams/{team_id}/rankings",
            TeamRankingsResponse,
            sport=sport,
            division=division,
            gender=gender,
            season=season,
            ranking_system=ranking_system,
        )


class AsyncTeams:
    def __init__(self, client) -> None:
        self._client = client

    async def list(
        self,
        *,
        sport: str,
        division: str,
        gender: Optional[str] = None,
        conference: Optional[str] = None,
        school: Optional[str] = None,
        school_id: Optional[str] = None,
        id: Optional[str] = None,
        name: Optional[str] = None,
        q: Optional[str] = None,
        ipeds_unitid: Optional[int] = None,
        region: Optional[str] = None,
        region_not: Optional[str] = None,
        country: Optional[str] = None,
        country_not: Optional[str] = None,
        state: Optional[str] = None,
        state_not: Optional[str] = None,
        city: Optional[str] = None,
        status: Optional[str] = None,
        roster_changed_since: Optional[str] = None,
        coaches_changed_since: Optional[str] = None,
        conference_not: Optional[str] = None,
        control: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> AsyncPage[TeamSummary]:
        """Teams in a sport/division scope, alphabetical. `ipeds_unitid`
        filters to the school with that federal IPEDS UNITID."""

        async def fetch(c: Optional[str]) -> AsyncPage[TeamSummary]:
            raw = await self._client.request(
                "GET",
                "/v1/teams",
                params={
                    "sport": sport,
                    "division": division,
                    "gender": gender,
                    "conference": conference,
                    "school": school, "school_id": school_id, "id": id, "name": name, "q": q,
                    "ipeds_unitid": ipeds_unitid,
                    "region": region,
                    "region_not": region_not,
                    "country": country,
                    "country_not": country_not,
                    "state": state,
                    "state_not": state_not,
                    "city": city,
                    "status": status,
                    "roster_changed_since": roster_changed_since,
                    "coaches_changed_since": coaches_changed_since,
                    "conference_not": conference_not,
                    "control": control,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = TeamPage.model_validate(raw)
            return AsyncPage(parsed.data, parsed.next_cursor, parsed.has_more, fetch,
                             school_resolutions=parsed.school_resolutions)

        return await fetch(cursor)

    async def get(
        self,
        team_id: int,
        *,
        sport: Optional[str] = None,
        division: Optional[str] = None,
        gender: Optional[str] = None,
    ) -> TeamDetail:
        """One team plus its per-season records.

        `sport`, `gender` and `division` are optional: left out, they are the
        record's own. Given, a record outside them is a 404 that names the
        scope it is in."""
        return await self._client.get_model(
            f"/v1/teams/{team_id}",
            TeamDetail,
            sport=sport,
            division=division,
            gender=gender,
        )

    async def roster(
        self,
        team_id: int,
        *,
        sport: Optional[str] = None,
        division: Optional[str] = None,
        gender: Optional[str] = None,
        season: Optional[str] = None,
        class_level: Optional[str] = None,
        class_level_not: Optional[str] = None,
        class_redshirt: Optional[bool] = None,
        seasons_remaining_min: Optional[int] = None,
        eligibility_confidence: Optional[str] = None,
        q: Optional[str] = None,
        position: Optional[str] = None,
        position_not: Optional[str] = None,
        class_year: Optional[str] = None,
        class_year_not: Optional[str] = None,
        jersey_number: Optional[str] = None,
        home_state: Optional[str] = None,
        home_country: Optional[str] = None,
        is_verified: Optional[bool] = None,
        membership_source: Optional[str] = None,
        include_departed: Optional[bool] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> AsyncTeamRosterPage:
        """A team's roster for a season (identity fields only). Narrow it by
        name (`q`), position, class, jersey number, home state or country,
        claimed profiles (`is_verified`) and `membership_source` ('roster' or
        'box_score').

        The current roster holds only the athletes its source lists now; pass
        `include_departed=True` for everyone who was on the team at any point
        of the season. The page's `basis` says which of the two it is."""

        async def fetch(c: Optional[str]) -> AsyncTeamRosterPage:
            raw = await self._client.request(
                "GET",
                f"/v1/teams/{team_id}/roster",
                params={
                    "sport": sport,
                    "division": division,
                    "gender": gender,
                    "season": season,
                    "class_level": class_level,
                    "class_level_not": class_level_not,
                    "class_redshirt": class_redshirt,
                    "seasons_remaining_min": seasons_remaining_min,
                    "eligibility_confidence": eligibility_confidence,
                    "q": q,
                    "position": position,
                    "position_not": position_not,
                    "class_year": class_year,
                    "class_year_not": class_year_not,
                    "jersey_number": jersey_number,
                    "home_state": home_state,
                    "home_country": home_country,
                    "is_verified": is_verified,
                    "membership_source": membership_source,
                    "include_departed": include_departed,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = RosterPage.model_validate(raw)
            return AsyncTeamRosterPage(parsed, fetch)

        return await fetch(cursor)

    async def coaches(
        self,
        team_id: int,
        *,
        sport: Optional[str] = None,
        division: Optional[str] = None,
        gender: Optional[str] = None,
        season: Optional[str] = None,
        q: Optional[str] = None,
        role: Optional[str] = None,
        is_head_coach: Optional[bool] = None,
        staff_category: Optional[str] = None,
        on_behalf_of: Optional[int] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> TeamCoachesResponse:
        """A team's coaching staff for a season (defaults to the most recent
        season on record). `q` matches the coach's name and `role` the title
        (both contain, case-insensitive); `is_head_coach` splits head coaches
        from the rest; `staff_category` (comma-separated: coach,
        program_staff, support_staff, not_staff, unclassified, unknown) keeps
        only those staff kinds, e.g. 'coach' for coaches only.

        The whole staff comes back in one response unless `limit` is given;
        then pass `next_cursor` as `cursor` for the rest.

        `on_behalf_of` (Enterprise): player id of a managed athlete who has
        authorized your account. Contact fields are then evaluated against
        that athlete's verified claim, audited, and billed at the delegated
        coach-contact rate."""
        return await self._client.get_model(
            f"/v1/teams/{team_id}/coaches",
            TeamCoachesResponse,
            sport=sport,
            division=division,
            gender=gender,
            season=season,
            q=q,
            role=role,
            is_head_coach=is_head_coach,
            staff_category=staff_category,
            on_behalf_of=on_behalf_of,
            limit=limit,
            cursor=cursor,
        )

    async def postseason(
        self,
        team_id: int,
        *,
        sport: Optional[str] = None,
        division: Optional[str] = None,
        gender: Optional[str] = None,
        season: Optional[str] = None,
        kind: Optional[str] = None,
    ) -> TeamPostseasonResponse:
        """What a team won and how far it went, season by season: national
        tournaments, bowl games, and conference titles."""
        return await self._client.get_model(
            f"/v1/teams/{team_id}/postseason",
            TeamPostseasonResponse,
            sport=sport,
            division=division,
            gender=gender,
            season=season,
            kind=kind,
        )

    async def rankings(
        self,
        team_id: int,
        *,
        sport: Optional[str] = None,
        division: Optional[str] = None,
        gender: Optional[str] = None,
        season: Optional[str] = None,
        ranking_system: Optional[str] = None,
    ) -> TeamRankingsResponse:
        """Where a team stands, or finished, in each national ranking, season by
        season (RPI, NET, NPI, coaches polls, ITA, Clippd, USCHO)."""
        return await self._client.get_model(
            f"/v1/teams/{team_id}/rankings",
            TeamRankingsResponse,
            sport=sport,
            division=division,
            gender=gender,
            season=season,
            ranking_system=ranking_system,
        )
