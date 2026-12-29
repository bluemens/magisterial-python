# Games: schedules/results list plus per-game box scores and play-by-play.

from __future__ import annotations

from typing import Optional

from .._pagination import AsyncPage, SyncPage
from ..types import GameFixture, GamePage, GameSummary


class Games:
    def __init__(self, client) -> None:
        self._client = client

    def list(
        self,
        *,
        sport: str,
        division: Optional[str] = None,
        gender: Optional[str] = None,
        team_id: Optional[int] = None,
        season: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        status: Optional[str] = None,
        region: Optional[str] = None,
        opponent_id: Optional[str] = None,
        home_team_id: Optional[str] = None,
        away_team_id: Optional[str] = None,
        winner_team_id: Optional[str] = None,
        status_not: Optional[str] = None,
        game_date_min: Optional[str] = None,
        game_date_max: Optional[str] = None,
        conference: Optional[str] = None,
        conference_game: Optional[bool] = None,
        neutral_site: Optional[bool] = None,
        venue: Optional[str] = None,
        location: Optional[str] = None,
        attendance_min: Optional[int] = None,
        attendance_max: Optional[int] = None,
        home_score_min: Optional[int] = None,
        home_score_max: Optional[int] = None,
        away_score_min: Optional[int] = None,
        away_score_max: Optional[int] = None,
        has_boxscore: Optional[bool] = None,
        sort_by: Optional[str] = None,
        sort_order: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> SyncPage[GameFixture]:
        """Games in a sport/division scope, newest first by default.

        Pass `division` unless you supply one `team_id`. With one team and
        no division, its division and gender are inferred.
        Filter by team (`team_id`, with `opponent_id` for a head-to-head),
        home, away or winning team, season, date range, status ('scheduled' |
        'final' | 'postponed' | 'cancelled' | 'forfeit'), conference,
        conference or neutral-site games, venue, location, attendance and
        score ranges, and box-score availability. Id filters take one id or
        several comma-separated. `sort_by`: 'game_date' (default) |
        'attendance' | 'home_score' | 'away_score'; `sort_order`: 'ascending'
        | 'descending' (default). `is_exhibition` says whether a game is an
        exhibition, and `home_is_exhibition` / `away_is_exhibition` whether it
        is one for that side's record."""

        def fetch(c: Optional[str]) -> SyncPage[GameFixture]:
            raw = self._client.request(
                "GET",
                "/v1/games",
                params={
                    "sport": sport,
                    "division": division,
                    "gender": gender,
                    "team_id": team_id,
                    "season": season,
                    "date_from": date_from,
                    "date_to": date_to,
                    "status": status,
                    "region": region,
                    "opponent_id": opponent_id,
                    "home_team_id": home_team_id,
                    "away_team_id": away_team_id,
                    "winner_team_id": winner_team_id,
                    "status_not": status_not,
                    "game_date_min": game_date_min,
                    "game_date_max": game_date_max,
                    "conference": conference,
                    "conference_game": conference_game,
                    "neutral_site": neutral_site,
                    "venue": venue,
                    "location": location,
                    "attendance_min": attendance_min,
                    "attendance_max": attendance_max,
                    "home_score_min": home_score_min,
                    "home_score_max": home_score_max,
                    "away_score_min": away_score_min,
                    "away_score_max": away_score_max,
                    "has_boxscore": has_boxscore,
                    "sort_by": sort_by,
                    "sort_order": sort_order,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = GamePage.model_validate(raw)
            return SyncPage(parsed.data, parsed.next_cursor, parsed.has_more, fetch)

        return fetch(cursor)

    def get(
        self,
        game_id: int,
        *,
        sport: Optional[str] = None,
        division: Optional[str] = None,
        gender: Optional[str] = None,
    ) -> GameSummary:
        """One game: the fixture, both teams' and every player's box score, play
        by play, and `shots` (basketball and soccer), where covered.

        `sport`, `gender` and `division` are optional: left out, they are the
        record's own. Given, a record outside them is a 404 that names the
        scope it is in."""
        return self._client.get_model(
            f"/v1/games/{game_id}",
            GameSummary,
            sport=sport,
            division=division,
            gender=gender,
        )


class AsyncGames:
    def __init__(self, client) -> None:
        self._client = client

    async def list(
        self,
        *,
        sport: str,
        division: Optional[str] = None,
        gender: Optional[str] = None,
        team_id: Optional[int] = None,
        season: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        status: Optional[str] = None,
        region: Optional[str] = None,
        opponent_id: Optional[str] = None,
        home_team_id: Optional[str] = None,
        away_team_id: Optional[str] = None,
        winner_team_id: Optional[str] = None,
        status_not: Optional[str] = None,
        game_date_min: Optional[str] = None,
        game_date_max: Optional[str] = None,
        conference: Optional[str] = None,
        conference_game: Optional[bool] = None,
        neutral_site: Optional[bool] = None,
        venue: Optional[str] = None,
        location: Optional[str] = None,
        attendance_min: Optional[int] = None,
        attendance_max: Optional[int] = None,
        home_score_min: Optional[int] = None,
        home_score_max: Optional[int] = None,
        away_score_min: Optional[int] = None,
        away_score_max: Optional[int] = None,
        has_boxscore: Optional[bool] = None,
        sort_by: Optional[str] = None,
        sort_order: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> AsyncPage[GameFixture]:
        """Games in a sport/division scope, newest first by default.

        Pass `division` unless you supply one `team_id`. With one team and
        no division, its division and gender are inferred.
        Filter by team (`team_id`, with `opponent_id` for a head-to-head),
        home, away or winning team, season, date range, status ('scheduled' |
        'final' | 'postponed' | 'cancelled' | 'forfeit'), conference,
        conference or neutral-site games, venue, location, attendance and
        score ranges, and box-score availability. Id filters take one id or
        several comma-separated. `sort_by`: 'game_date' (default) |
        'attendance' | 'home_score' | 'away_score'; `sort_order`: 'ascending'
        | 'descending' (default). `is_exhibition` says whether a game is an
        exhibition, and `home_is_exhibition` / `away_is_exhibition` whether it
        is one for that side's record."""

        async def fetch(c: Optional[str]) -> AsyncPage[GameFixture]:
            raw = await self._client.request(
                "GET",
                "/v1/games",
                params={
                    "sport": sport,
                    "division": division,
                    "gender": gender,
                    "team_id": team_id,
                    "season": season,
                    "date_from": date_from,
                    "date_to": date_to,
                    "status": status,
                    "region": region,
                    "opponent_id": opponent_id,
                    "home_team_id": home_team_id,
                    "away_team_id": away_team_id,
                    "winner_team_id": winner_team_id,
                    "status_not": status_not,
                    "game_date_min": game_date_min,
                    "game_date_max": game_date_max,
                    "conference": conference,
                    "conference_game": conference_game,
                    "neutral_site": neutral_site,
                    "venue": venue,
                    "location": location,
                    "attendance_min": attendance_min,
                    "attendance_max": attendance_max,
                    "home_score_min": home_score_min,
                    "home_score_max": home_score_max,
                    "away_score_min": away_score_min,
                    "away_score_max": away_score_max,
                    "has_boxscore": has_boxscore,
                    "sort_by": sort_by,
                    "sort_order": sort_order,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = GamePage.model_validate(raw)
            return AsyncPage(parsed.data, parsed.next_cursor, parsed.has_more, fetch)

        return await fetch(cursor)

    async def get(
        self,
        game_id: int,
        *,
        sport: Optional[str] = None,
        division: Optional[str] = None,
        gender: Optional[str] = None,
    ) -> GameSummary:
        """One game: the fixture, both teams' and every player's box score, play
        by play, and `shots` (basketball and soccer), where covered.

        `sport`, `gender` and `division` are optional: left out, they are the
        record's own. Given, a record outside them is a 404 that names the
        scope it is in."""
        return await self._client.get_model(
            f"/v1/games/{game_id}",
            GameSummary,
            sport=sport,
            division=division,
            gender=gender,
        )
