"""v0.12.0 surface: the high-school registry (GET /v1/high-schools, GET
/v1/high-schools/{id}), the transfers feed (GET /v1/transfers), and the
filters the earlier methods lacked. Each new method is checked for the request
it sends and the model it returns, against an httpx.MockTransport (no
network). tests/test_spec_coverage.py checks every parameter of every
operation reaches the wire."""

from __future__ import annotations

import asyncio
import datetime as dt
import json

import httpx

from magisterial import AsyncMagisterial, Magisterial
from magisterial.types import (
    HighSchool,
    NearPoint,
    NumberRange,
    TransferFeedRecord,
)

API_KEY = "mag_test_abc123"


def make_client(handler) -> Magisterial:
    return Magisterial(
        api_key=API_KEY,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def make_async_client(handler) -> AsyncMagisterial:
    return AsyncMagisterial(
        api_key=API_KEY,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )


HIGH_SCHOOL = {
    "id": 51,
    "nces_id": "390437603297",
    "name": "Upper Arlington High School",
    "city": "Upper Arlington",
    "state": "OH",
    "country": "US",
    "control": "public",
    "registry": "nces_ccd",
    "status": "open",
}

TRANSFER = {
    "id": 9001,
    "person_id": 77,
    "sport_path": "womens-volleyball",
    "from_team_id": 10,
    "from_school_id": 110,
    "from_school_name": "School A",
    "from_division": "D2",
    "to_team_id": 20,
    "to_school_id": 120,
    "to_school_name": "School B",
    "to_division": "D1",
    "first_season_to": "2026",
    "created_at": "2026-12-05T21:14:03.481207Z",
}


def test_high_schools_list_pages_and_parses():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if "cursor" not in request.url.params:
            return httpx.Response(
                200,
                json={"data": [HIGH_SCHOOL], "next_cursor": "c2", "has_more": True},
            )
        return httpx.Response(
            200,
            json={"data": [{**HIGH_SCHOOL, "id": 52}], "next_cursor": None, "has_more": False},
        )

    client = make_client(handler)
    page = client.high_schools.list(q="arlington", state="OH,MI", limit=1)
    assert seen[0].url.path == "/v1/high-schools"
    assert dict(seen[0].url.params) == {"q": "arlington", "state": "OH,MI", "limit": "1"}
    assert isinstance(page.data[0], HighSchool)
    assert page.data[0].nces_id == "390437603297"
    assert [s.id for s in page.auto_paging_iter()] == [51, 52]
    assert seen[1].url.params["cursor"] == "c2"
    assert seen[1].url.params["q"] == "arlington"


def test_high_schools_get():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/high-schools/51"
        assert not request.url.params
        return httpx.Response(200, json=HIGH_SCHOOL)

    school = make_client(handler).high_schools.get(51)
    assert isinstance(school, HighSchool)
    assert school.state == "OH"


def test_async_high_schools():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/high-schools/51":
            return httpx.Response(200, json=HIGH_SCHOOL)
        assert request.url.params["nces_id"] == "390437603297"
        return httpx.Response(200, json={"data": [HIGH_SCHOOL], "has_more": False})

    async def run():
        client = make_async_client(handler)
        page = await client.high_schools.list(nces_id="390437603297")
        school = await client.high_schools.get(51)
        return page, school

    page, school = asyncio.run(run())
    assert page.data[0].id == 51
    assert school.name == "Upper Arlington High School"


def test_transfers_list_takes_a_datetime_since():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"data": [TRANSFER], "next_cursor": None, "has_more": False})

    since = dt.datetime(2026, 12, 1, 8, 30, tzinfo=dt.timezone.utc)
    page = make_client(handler).transfers.list(
        sport_path="womens-volleyball", division="D1,D2", season="2026", since=since
    )
    assert seen[0].url.path == "/v1/transfers"
    assert dict(seen[0].url.params) == {
        "sport_path": "womens-volleyball",
        "division": "D1,D2",
        "season": "2026",
        "since": "2026-12-01T08:30:00+00:00",
    }
    record = page.data[0]
    assert isinstance(record, TransferFeedRecord)
    assert (record.from_division, record.to_division, record.person_id) == ("D2", "D1", 77)


def test_async_transfers_list():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["since"] == "2026-12-01T00:00:00Z"
        return httpx.Response(200, json={"data": [TRANSFER], "has_more": False})

    async def run():
        return await make_async_client(handler).transfers.list(since="2026-12-01T00:00:00Z")

    assert asyncio.run(run()).data[0].id == 9001


def test_players_search_sends_models_as_json_objects():
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"data": [], "next_cursor": None, "has_more": False})

    make_client(handler).players.search(
        sport="soccer",
        division="D3",
        name="Jack Hobday",
        position_not=["GK"],
        near=NearPoint(latitude=41.5, longitude=-81.6, miles=50),
        stats={"g": NumberRange(min=10), "gaa": {"max": 1.2}},
        home_state="OH",
    )
    assert bodies[0] == {
        "sport": "soccer",
        "division": "D3",
        "name": "Jack Hobday",
        "position_not": ["GK"],
        "near": {"latitude": 41.5, "longitude": -81.6, "miles": 50.0},
        "stats": {"g": {"min": 10.0}, "gaa": {"max": 1.2}},
        "home_state": "OH",
    }


def test_portal_list_takes_a_datetime_until():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"data": [], "next_cursor": None, "has_more": False})

    make_client(handler).portal.list(
        sport="soccer",
        division="D1",
        until=dt.datetime(2026, 12, 6, tzinfo=dt.timezone.utc),
        is_grad_transfer=True,
        sort_by="initiated_date",
    )
    params = seen[0].url.params
    assert params["until"] == "2026-12-06T00:00:00+00:00"
    assert params["is_grad_transfer"] == "true"
    assert params["sort_by"] == "initiated_date"


def test_team_coaches_filters():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"data": [], "team_id": 5, "season": "2026"})

    make_client(handler).teams.coaches(
        5, sport="soccer", division="D1", staff_category="coach", is_head_coach=False, role="assistant"
    )
    params = seen[0].url.params
    assert seen[0].url.path == "/v1/teams/5/coaches"
    assert params["staff_category"] == "coach"
    assert params["is_head_coach"] == "false"
    assert params["role"] == "assistant"
