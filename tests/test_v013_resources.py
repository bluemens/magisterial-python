"""v0.13.0 surface: game shots and exhibition marks, one coach, rankings, the
event log, webhook endpoints, game completeness, and record reads without a
scope."""

from __future__ import annotations

import asyncio
import datetime as dt
import json

import httpx
import pytest

from magisterial import AsyncMagisterial, Magisterial, TeamRosterPage, types


def make_client(handler) -> Magisterial:
    return Magisterial(
        api_key="mag_test_x",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def recording(payload, seen, status=200):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        body = payload.pop(0) if isinstance(payload, list) else payload
        return httpx.Response(status, json=body)

    return handler


def test_a_basketball_game_carries_its_shots_and_exhibition_marks():
    seen = []
    game = {
        "id": 7,
        "detail": {
            "game": {
                "id": 7,
                "is_exhibition": True,
                "home_is_exhibition": True,
                "away_is_exhibition": False,
            },
            "shots": [
                {"seq": 1, "side": "home", "made": True, "is_three": True, "points": 3, "distance_ft": 23.5}
            ],
        },
    }
    result = make_client(recording(game, seen)).games.get(7)
    assert seen[0].url.path == "/v1/games/7"
    assert not seen[0].url.params
    assert result.detail.shots[0].is_three is True
    assert result.detail.shots[0].distance_ft == 23.5
    assert result.detail.game.home_is_exhibition is True
    assert result.detail.game.away_is_exhibition is False


def test_coach_get():
    seen = []
    payload = {"coach": {"id": 12, "name": "Pat Doe"}, "career": [{"school": "Kenyon"}], "contacts_included": False}
    coach = make_client(recording(payload, seen)).coaches.get(12)
    assert seen[0].url.path == "/v1/coaches/12"
    assert isinstance(coach, types.CoachDetail)
    assert coach.coach.name == "Pat Doe"


RELEASE = {
    "ranking_system": "NET", "division": "D1", "season": "2027", "ranking_season": "2026-27",
    "release_date": "2026-12-28", "is_final": False, "team_count": 2,
}


def test_ranking_pages_carry_their_releases():
    seen = []
    pages = [
        {"data": [], "releases": [RELEASE], "next_cursor": "c2", "has_more": True},
        {"data": [], "releases": [RELEASE], "next_cursor": None, "has_more": False},
    ]
    page = make_client(recording(pages, seen)).rankings.get(
        sport="basketball", gender="men", division="D1", ranking_system="NET"
    )
    assert [p.releases[0].team_count for p in page.iter_pages()] == [2, 2]
    assert seen[1].url.params["cursor"] == "c2"
    assert seen[1].url.params["ranking_system"] == "NET"


def test_roster_page_says_what_the_listing_is():
    payload = {
        "data": [], "season": "2027", "season_label": "2026-27", "basis": "listed",
        "coverage": "held", "latest_season": "2027", "latest_season_count": 15,
        "unidentified_count": 1, "listed_at": "2026-12-28T00:00:00Z", "program_status": "active",
    }
    page = make_client(recording(payload, [])).teams.roster(5)
    assert isinstance(page, TeamRosterPage)
    assert (page.basis, page.season_label, page.latest_season_count) == ("listed", "2026-27", 15)
    assert (page.season, page.program_status, page.unidentified_count) == ("2027", "active", 1)
    assert page.listed_at.year == 2026


def test_event_long_poll_outlasts_the_client_timeout():
    seen = []
    event = {"seq": 4, "id": "evt_4", "type": "game.final", "created_at": "2026-12-28T00:00:00Z", "data": {"x": 1}}
    client = make_client(recording({"data": [event], "next_cursor": "tail", "has_more": False}, seen))
    page = client.events.list(after="abc", types="game.*", wait=20)
    assert seen[0].extensions["timeout"]["read"] == 50.0
    assert seen[0].url.params["after"] == "abc"
    # The tail cursor survives the last page, and iteration stops there.
    assert page.next_cursor == "tail"
    assert [e.id for e in page.auto_paging_iter()] == ["evt_4"]
    assert len(seen) == 1


def test_game_completeness_page_fields():
    payload = {"data": [], "total_rows": 0, "pending": ["mens-golf"], "not_applicable": []}
    page = make_client(recording(payload, [])).reference.game_completeness(sport="basketball")
    assert (page.total_rows, page.pending, page.not_applicable) == (0, ["mens-golf"], [])


ENDPOINT = {"id": "we_1", "url": "https://x.test/h", "event_types": ["ping"], "enabled": True, "created_at": "2026-12-28T00:00:00Z"}


@pytest.mark.parametrize(
    "kwargs, body",
    [
        ({"enabled": False}, {"enabled": False}),
        ({"filters": None}, {"filters": None}),
        ({"filters": types.WebhookFilters(divisions=["D1"])}, {"filters": {"divisions": ["D1"]}}),
        ({"filters": {"sport_paths": ["mens-basketball"]}}, {"filters": {"sport_paths": ["mens-basketball"]}}),
    ],
)
def test_webhook_update_sends_only_what_changes(kwargs, body):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(500, json={})

    client = make_client(handler)
    with pytest.raises(Exception):
        client.webhook_endpoints.update("we_1", **kwargs)
    # A PATCH is not retried.
    assert len(seen) == 1
    assert seen[0].method == "PATCH"
    assert json.loads(seen[0].content) == body


def test_webhook_writes_are_not_retried():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(503, json={})

    hooks = make_client(handler).webhook_endpoints
    for write in (
        lambda: hooks.create(url="https://x.test/h", event_types=["ping"]),
        lambda: hooks.replay("we_1", after=4),
        lambda: hooks.rotate_secret("we_1"),
        lambda: hooks.test("we_1"),
    ):
        with pytest.raises(Exception):
            write()
    assert len(calls) == 4


def test_async_pages_follow_the_cursor():
    seen = []
    pages = [
        {"data": [], "releases": [RELEASE], "next_cursor": "c2", "has_more": True},
        {"data": [], "releases": [], "next_cursor": None, "has_more": False},
    ]

    async def run():
        async with AsyncMagisterial(
            api_key="mag_test_x",
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(recording(pages, seen))),
        ) as client:
            page = await client.rankings.get(sport="basketball", division="D1", ranking_system="NET")
            return [len(p.releases) async for p in page.iter_pages()]

    assert asyncio.run(run()) == [1, 0]


def test_the_retired_portal_feed_is_gone():
    assert not hasattr(make_client(lambda r: httpx.Response(200, json={})), "portal")


@pytest.mark.parametrize("sent", ["2026-12-29T11:52:56.822144", "2026-12-29T11:52:56.822144Z", "2026-12-29T06:52:56.822144-05:00"])
def test_a_timestamp_is_always_aware_and_none_sent_means_utc(sent):
    """GET /v1/transfers sends `created_at` without an offset; 0.12.0 refused
    the whole page for it."""
    payload = {"data": [{"id": 1, "created_at": sent}], "next_cursor": None, "has_more": False}
    row = make_client(recording(payload, [])).transfers.list().data[0]
    assert row.created_at == dt.datetime(2026, 12, 29, 11, 52, 56, 822144, tzinfo=dt.timezone.utc)
    assert row.created_at.tzinfo is not None
