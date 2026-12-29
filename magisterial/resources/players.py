# Players: search, profile, season history.

from __future__ import annotations

from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel

from .._pagination import AsyncPage, SyncPage
from ..types import (
    NearPoint,
    NumberRange,
    PlayerDetail,
    PlayerSearchPage,
    PlayerSeasonsResponse,
    PlayerSummary,
    SwimTime,
    SwimTimesPage,
)


# A filter that takes one value, an array of values, or a comma-separated
# string (any of).
StrOrList = Union[str, List[str]]
# Inclusive bounds keyed by stat field or event code, e.g.
# {"g": {"min": 10}, "gaa": {"max": 1.2}}.
Ranges = Dict[str, Union[NumberRange, Dict[str, float]]]


def _jsonable(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(exclude_none=True)
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    return value


def _search_body(**fields: Any) -> Dict[str, Any]:
    """The POST /v1/players/search body: every field passed, with models
    (``NearPoint``, ``NumberRange``) as their JSON objects."""
    return {k: _jsonable(v) for k, v in fields.items() if v is not None}


class Players:
    def __init__(self, client) -> None:
        self._client = client

    def search(
        self,
        *,
        sport: str,
        division: str,
        gender: Optional[str] = None,
        name: Optional[str] = None,
        player_id: Optional[List[int]] = None,
        school: Optional[StrOrList] = None,
        school_id: Optional[List[int]] = None,
        team_id: Optional[List[int]] = None,
        team_name: Optional[StrOrList] = None,
        team_name_not: Optional[StrOrList] = None,
        conference: Optional[StrOrList] = None,
        conference_not: Optional[StrOrList] = None,
        region: Optional[StrOrList] = None,
        region_not: Optional[StrOrList] = None,
        position: Optional[StrOrList] = None,
        position_not: Optional[StrOrList] = None,
        class_year: Optional[StrOrList] = None,
        class_year_not: Optional[StrOrList] = None,
        class_level: Optional[StrOrList] = None,
        class_level_not: Optional[StrOrList] = None,
        class_redshirt: Optional[bool] = None,
        height_inches_min: Optional[int] = None,
        height_inches_max: Optional[int] = None,
        hometown: Optional[str] = None,
        near: Optional[Union[NearPoint, Dict[str, float]]] = None,
        home_state: Optional[StrOrList] = None,
        home_state_not: Optional[StrOrList] = None,
        home_country: Optional[StrOrList] = None,
        home_country_not: Optional[StrOrList] = None,
        high_school: Optional[StrOrList] = None,
        high_school_nces_id: Optional[StrOrList] = None,
        high_school_id: Optional[List[int]] = None,
        high_school_kind: Optional[StrOrList] = None,
        major: Optional[StrOrList] = None,
        minor: Optional[StrOrList] = None,
        jersey_number: Optional[StrOrList] = None,
        bats: Optional[StrOrList] = None,
        throws: Optional[StrOrList] = None,
        season: Optional[StrOrList] = None,
        stats: Optional[Ranges] = None,
        track_event: Optional[StrOrList] = None,
        track_marks: Optional[Ranges] = None,
        track_discipline: Optional[StrOrList] = None,
        track_season: Optional[StrOrList] = None,
        swim_discipline: Optional[StrOrList] = None,
        swim_event_group: Optional[StrOrList] = None,
        swim_board: Optional[StrOrList] = None,
        swim_event: Optional[StrOrList] = None,
        swim_marks: Optional[Ranges] = None,
        sort_by: Optional[str] = None,
        sort_order: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> SyncPage[PlayerSummary]:
        """Search players within a sport/division scope. Every field of the
        POST /v1/players/search body is a keyword argument: identity (`name`,
        `player_id`, school and team), conference and region, position and
        class, height, jersey number, hometown (`near` takes latitude,
        longitude and miles), high school, academics, `stats` ranges keyed by
        the sport's stat fields, and the track and swim event filters. Every
        `*_not` field excludes. Sortable stat fields come from
        ``client.reference.filter_catalog()``."""
        body = _search_body(
            sport=sport,
            division=division,
            gender=gender,
            name=name,
            player_id=player_id,
            school=school,
            school_id=school_id,
            team_id=team_id,
            team_name=team_name,
            team_name_not=team_name_not,
            conference=conference,
            conference_not=conference_not,
            region=region,
            region_not=region_not,
            position=position,
            position_not=position_not,
            class_year=class_year,
            class_year_not=class_year_not,
            class_level=class_level,
            class_level_not=class_level_not,
            class_redshirt=class_redshirt,
            height_inches_min=height_inches_min,
            height_inches_max=height_inches_max,
            hometown=hometown,
            near=near,
            home_state=home_state,
            home_state_not=home_state_not,
            home_country=home_country,
            home_country_not=home_country_not,
            high_school=high_school,
            high_school_nces_id=high_school_nces_id,
            high_school_id=high_school_id,
            high_school_kind=high_school_kind,
            major=major,
            minor=minor,
            jersey_number=jersey_number,
            bats=bats,
            throws=throws,
            season=season,
            stats=stats,
            track_event=track_event,
            track_marks=track_marks,
            track_discipline=track_discipline,
            track_season=track_season,
            swim_discipline=swim_discipline,
            swim_event_group=swim_event_group,
            swim_board=swim_board,
            swim_event=swim_event,
            swim_marks=swim_marks,
            sort_by=sort_by,
            sort_order=sort_order,
            limit=limit,
            cursor=cursor,
        )

        def fetch(page_body: Dict[str, Any]) -> SyncPage[PlayerSummary]:
            # POST, but a pure read — safe to retry.
            raw = self._client.request(
                "POST", "/v1/players/search", json=page_body, retryable=True
            )
            parsed = PlayerSearchPage.model_validate(raw)
            return SyncPage(
                parsed.data,
                parsed.next_cursor,
                parsed.has_more,
                lambda c: fetch({**page_body, "cursor": c}),
                school_resolutions=parsed.school_resolutions,
            )

        return fetch(body)

    def get(
        self,
        player_id: int,
        *,
        sport: Optional[str] = None,
        division: Optional[str] = None,
        gender: Optional[str] = None,
    ) -> PlayerDetail:
        """Full profile: identity, season stats, accolades, career.

        `sport`, `gender` and `division` are optional: left out, they are the
        record's own. Given, a record outside them is a 404 that names the
        scope it is in."""
        return self._client.get_model(
            f"/v1/players/{player_id}",
            PlayerDetail,
            sport=sport,
            division=division,
            gender=gender,
        )

    def seasons(
        self,
        player_id: int,
        *,
        sport: Optional[str] = None,
        division: Optional[str] = None,
        gender: Optional[str] = None,
    ) -> PlayerSeasonsResponse:
        """Season-by-season stats and accolades only."""
        return self._client.get_model(
            f"/v1/players/{player_id}/seasons",
            PlayerSeasonsResponse,
            sport=sport,
            division=division,
            gender=gender,
        )


    def times(
        self,
        player_id: int,
        *,
        sport: Optional[str] = None,
        division: Optional[str] = None,
        gender: Optional[str] = None,
        event: Optional[str] = None,
        course: Optional[str] = None,
        season: Optional[str] = None,
        best_only: Optional[bool] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> SyncPage[SwimTime]:
        """A swimmer's or diver's legal swims and dives, newest first, with meet,
        event, round, place, time or points, and splits."""

        def fetch(c: Optional[str]) -> SyncPage[SwimTime]:
            raw = self._client.request(
                "GET",
                f"/v1/players/{player_id}/times",
                params={
                    "sport": sport,
                    "division": division,
                    "gender": gender,
                    "event": event,
                    "course": course,
                    "season": season,
                    "best_only": best_only,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = SwimTimesPage.model_validate(raw)
            return SyncPage(parsed.data, parsed.next_cursor, parsed.has_more, fetch)

        return fetch(cursor)


class AsyncPlayers:
    def __init__(self, client) -> None:
        self._client = client

    async def search(
        self,
        *,
        sport: str,
        division: str,
        gender: Optional[str] = None,
        name: Optional[str] = None,
        player_id: Optional[List[int]] = None,
        school: Optional[StrOrList] = None,
        school_id: Optional[List[int]] = None,
        team_id: Optional[List[int]] = None,
        team_name: Optional[StrOrList] = None,
        team_name_not: Optional[StrOrList] = None,
        conference: Optional[StrOrList] = None,
        conference_not: Optional[StrOrList] = None,
        region: Optional[StrOrList] = None,
        region_not: Optional[StrOrList] = None,
        position: Optional[StrOrList] = None,
        position_not: Optional[StrOrList] = None,
        class_year: Optional[StrOrList] = None,
        class_year_not: Optional[StrOrList] = None,
        class_level: Optional[StrOrList] = None,
        class_level_not: Optional[StrOrList] = None,
        class_redshirt: Optional[bool] = None,
        height_inches_min: Optional[int] = None,
        height_inches_max: Optional[int] = None,
        hometown: Optional[str] = None,
        near: Optional[Union[NearPoint, Dict[str, float]]] = None,
        home_state: Optional[StrOrList] = None,
        home_state_not: Optional[StrOrList] = None,
        home_country: Optional[StrOrList] = None,
        home_country_not: Optional[StrOrList] = None,
        high_school: Optional[StrOrList] = None,
        high_school_nces_id: Optional[StrOrList] = None,
        high_school_id: Optional[List[int]] = None,
        high_school_kind: Optional[StrOrList] = None,
        major: Optional[StrOrList] = None,
        minor: Optional[StrOrList] = None,
        jersey_number: Optional[StrOrList] = None,
        bats: Optional[StrOrList] = None,
        throws: Optional[StrOrList] = None,
        season: Optional[StrOrList] = None,
        stats: Optional[Ranges] = None,
        track_event: Optional[StrOrList] = None,
        track_marks: Optional[Ranges] = None,
        track_discipline: Optional[StrOrList] = None,
        track_season: Optional[StrOrList] = None,
        swim_discipline: Optional[StrOrList] = None,
        swim_event_group: Optional[StrOrList] = None,
        swim_board: Optional[StrOrList] = None,
        swim_event: Optional[StrOrList] = None,
        swim_marks: Optional[Ranges] = None,
        sort_by: Optional[str] = None,
        sort_order: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> AsyncPage[PlayerSummary]:
        """Search players within a sport/division scope. Every field of the
        POST /v1/players/search body is a keyword argument: identity (`name`,
        `player_id`, school and team), conference and region, position and
        class, height, jersey number, hometown (`near` takes latitude,
        longitude and miles), high school, academics, `stats` ranges keyed by
        the sport's stat fields, and the track and swim event filters. Every
        `*_not` field excludes. Sortable stat fields come from
        ``client.reference.filter_catalog()``."""
        body = _search_body(
            sport=sport,
            division=division,
            gender=gender,
            name=name,
            player_id=player_id,
            school=school,
            school_id=school_id,
            team_id=team_id,
            team_name=team_name,
            team_name_not=team_name_not,
            conference=conference,
            conference_not=conference_not,
            region=region,
            region_not=region_not,
            position=position,
            position_not=position_not,
            class_year=class_year,
            class_year_not=class_year_not,
            class_level=class_level,
            class_level_not=class_level_not,
            class_redshirt=class_redshirt,
            height_inches_min=height_inches_min,
            height_inches_max=height_inches_max,
            hometown=hometown,
            near=near,
            home_state=home_state,
            home_state_not=home_state_not,
            home_country=home_country,
            home_country_not=home_country_not,
            high_school=high_school,
            high_school_nces_id=high_school_nces_id,
            high_school_id=high_school_id,
            high_school_kind=high_school_kind,
            major=major,
            minor=minor,
            jersey_number=jersey_number,
            bats=bats,
            throws=throws,
            season=season,
            stats=stats,
            track_event=track_event,
            track_marks=track_marks,
            track_discipline=track_discipline,
            track_season=track_season,
            swim_discipline=swim_discipline,
            swim_event_group=swim_event_group,
            swim_board=swim_board,
            swim_event=swim_event,
            swim_marks=swim_marks,
            sort_by=sort_by,
            sort_order=sort_order,
            limit=limit,
            cursor=cursor,
        )

        async def fetch(page_body: Dict[str, Any]) -> AsyncPage[PlayerSummary]:
            raw = await self._client.request(
                "POST", "/v1/players/search", json=page_body, retryable=True
            )
            parsed = PlayerSearchPage.model_validate(raw)
            return AsyncPage(
                parsed.data,
                parsed.next_cursor,
                parsed.has_more,
                lambda c: fetch({**page_body, "cursor": c}),
                school_resolutions=parsed.school_resolutions,
            )

        return await fetch(body)

    async def get(
        self,
        player_id: int,
        *,
        sport: Optional[str] = None,
        division: Optional[str] = None,
        gender: Optional[str] = None,
    ) -> PlayerDetail:
        """Full profile: identity, season stats, accolades, career.

        `sport`, `gender` and `division` are optional: left out, they are the
        record's own. Given, a record outside them is a 404 that names the
        scope it is in."""
        return await self._client.get_model(
            f"/v1/players/{player_id}",
            PlayerDetail,
            sport=sport,
            division=division,
            gender=gender,
        )

    async def seasons(
        self,
        player_id: int,
        *,
        sport: Optional[str] = None,
        division: Optional[str] = None,
        gender: Optional[str] = None,
    ) -> PlayerSeasonsResponse:
        """Season-by-season stats and accolades only."""
        return await self._client.get_model(
            f"/v1/players/{player_id}/seasons",
            PlayerSeasonsResponse,
            sport=sport,
            division=division,
            gender=gender,
        )

    async def times(
        self,
        player_id: int,
        *,
        sport: Optional[str] = None,
        division: Optional[str] = None,
        gender: Optional[str] = None,
        event: Optional[str] = None,
        course: Optional[str] = None,
        season: Optional[str] = None,
        best_only: Optional[bool] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> AsyncPage[SwimTime]:
        """A swimmer's or diver's legal swims and dives, newest first, with meet,
        event, round, place, time or points, and splits."""

        async def fetch(c: Optional[str]) -> AsyncPage[SwimTime]:
            raw = await self._client.request(
                "GET",
                f"/v1/players/{player_id}/times",
                params={
                    "sport": sport,
                    "division": division,
                    "gender": gender,
                    "event": event,
                    "course": course,
                    "season": season,
                    "best_only": best_only,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = SwimTimesPage.model_validate(raw)
            return AsyncPage(parsed.data, parsed.next_cursor, parsed.has_more, fetch)

        return await fetch(cursor)
