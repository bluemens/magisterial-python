"""v0.11.0 surface: the coaching-staff change feed (GET /v1/coaches/changes),
school ids and program status in exports and on team reads, the export
checkpoint, and coach ids on movements. Each method is checked for the
request it sends and the model it returns, against an httpx.MockTransport
(no network)."""

from __future__ import annotations

import datetime as dt
import json

import httpx
import pytest

from magisterial import (
    AsyncCoachChangesPage,
    AsyncMagisterial,
    CoachChangesPage,
    Magisterial,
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


def _entry(team_id: int, status: str = "active", staff=None) -> dict:
    return {
        "team": {
            "id": team_id,
            "name": f"Team {team_id}",
            "status": status,
            "school": {"id": 100 + team_id, "name": f"School {team_id}"},
        },
        "season": "2026",
        "coverage": "held",
        "changed_at": "2026-12-05T21:14:03.481207Z",
        "freshness": {"changed_at": "2026-12-05T21:14:03.481207Z"},
        "staff": staff
        if staff is not None
        else [{"id": team_id * 10, "name": "Sam Blake", "is_head_coach": True}],
    }


CHECKPOINT = "2026-12-06T00:12:45.918311Z"


def _coach_changes_handler(queries: list):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/v1/coaches/changes"
        query = dict(request.url.params)
        queries.append(query)
        if query.get("cursor") is None:
            body = {
                "data": [_entry(1), _entry(2, status="discontinued", staff=[])],
                "next_cursor": "c2",
                "has_more": True,
                "checkpoint": CHECKPOINT,
                "contacts_included": False,
                "contacts_unavailable_reason": "plan_required",
            }
        else:
            body = {
                "data": [_entry(3)],
                "next_cursor": None,
                "has_more": False,
                "checkpoint": CHECKPOINT,
                "contacts_included": False,
                "contacts_unavailable_reason": "plan_required",
            }
        return httpx.Response(200, json=body)

    return handler


def test_coach_changes_initial_load_follows_the_cursor():
    queries: list = []
    client = make_client(_coach_changes_handler(queries))

    page = client.coaches.changes(
        sport="soccer",
        division="D1,NAIA",
        gender="women",
        school_id="101,102,103",
        country="US",
        state="PA",
        staff_category="coach",
        limit=2,
    )

    assert isinstance(page, CoachChangesPage)
    assert page.has_more and page.next_cursor == "c2"
    assert page.checkpoint == dt.datetime(
        2026, 12, 6, 0, 12, 45, 918311, tzinfo=dt.timezone.utc
    )
    assert page.contacts_included is False
    assert page.contacts_unavailable_reason == "plan_required"
    assert page.data[1].team.status == "discontinued"
    assert page.data[1].staff == []
    assert page.data[0].team.school.id == 101
    assert page.data[0].staff[0].is_head_coach is True

    pages = list(page.iter_pages())
    assert [type(p) for p in pages] == [CoachChangesPage, CoachChangesPage]
    assert [e.team.id for p in pages for e in p] == [1, 2, 3]
    assert pages[-1].checkpoint is not None

    scope = {
        "sport": "soccer",
        "division": "D1,NAIA",
        "gender": "women",
        "school_id": "101,102,103",
        "country": "US",
        "state": "PA",
        "staff_category": "coach",
        "limit": "2",
    }
    assert queries == [scope, {**scope, "cursor": "c2"}]


def test_coach_changes_auto_paging_iter_reads_every_entry():
    queries: list = []
    client = make_client(_coach_changes_handler(queries))
    page = client.coaches.changes(sport="soccer", division="D1")
    assert [e.team.id for e in page.auto_paging_iter()] == [1, 2, 3]
    assert [q.get("cursor") for q in queries] == [None, "c2"]


def test_coach_changes_checkpoint_round_trips_as_since():
    queries: list = []
    client = make_client(_coach_changes_handler(queries))
    first = client.coaches.changes(sport="soccer", division="D1")
    last = list(first.iter_pages())[-1]

    client.coaches.changes(sport="soccer", division="D1", since=last.checkpoint)

    sent = queries[-1]["since"]
    assert dt.datetime.fromisoformat(sent) == dt.datetime.fromisoformat(
        CHECKPOINT.replace("Z", "+00:00")
    )
    assert sent == "2026-12-06T00:12:45.918311+00:00"


def test_coach_changes_since_string_is_sent_verbatim():
    queries: list = []
    client = make_client(_coach_changes_handler(queries))
    client.coaches.changes(sport="soccer", division="D1", since=CHECKPOINT)
    assert queries[0]["since"] == CHECKPOINT


def test_coach_changes_page_with_no_checkpoint_yet():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"data": [], "next_cursor": None, "has_more": False}
        )

    page = make_client(handler).coaches.changes(sport="soccer", division="D3")
    assert page.checkpoint is None
    assert page.contacts_included is False
    assert list(page.iter_pages()) == [page]


@pytest.mark.anyio
async def test_async_coach_changes_iter_pages():
    queries: list = []
    client = make_async_client(_coach_changes_handler(queries))
    page = await client.coaches.changes(
        sport="soccer", division="D1", since=dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc)
    )
    assert isinstance(page, AsyncCoachChangesPage)
    pages = [p async for p in page.iter_pages()]
    assert [type(p) for p in pages] == [AsyncCoachChangesPage, AsyncCoachChangesPage]
    assert pages[-1].checkpoint is not None
    assert [e.team.id async for e in page.auto_paging_iter()] == [1, 2, 3]
    assert queries[0]["since"] == "2026-12-01T00:00:00+00:00"
    await client.close()


def test_roster_program_status_survives_pagination():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/teams/7/roster"
        if request.url.params.get("cursor") is None:
            return httpx.Response(200, json={
                "season": "2025", "program_status": "discontinued",
                "data": [{"id": 1, "name": "Player 1"}],
                "next_cursor": "c2", "has_more": True,
            })
        return httpx.Response(200, json={
            "season": "2025", "program_status": "discontinued",
            "data": [{"id": 2, "name": "Player 2"}],
            "next_cursor": None, "has_more": False,
        })

    page = make_client(handler).teams.roster(7, sport="soccer", division="D3")
    assert page.program_status == "discontinued"
    assert [p.program_status for p in page.iter_pages()] == ["discontinued"] * 2


@pytest.mark.anyio
async def test_async_roster_program_status():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "season": "2026", "program_status": "active",
            "data": [], "next_cursor": None, "has_more": False,
        })

    client = make_async_client(handler)
    page = await client.teams.roster(7, sport="soccer", division="D3")
    assert page.program_status == "active"
    await client.close()


def test_team_coaches_program_status():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "data": [], "season": "2025", "program_status": "discontinued",
            "coverage": "discontinued",
        })

    staff = make_client(handler).teams.coaches(7, sport="soccer", division="D3")
    assert staff.program_status == "discontinued"


def test_export_school_and_region_filters_and_changes_checkpoint(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            assert json.loads(request.content) == {
                "dataset": "teams", "sport": "soccer", "division": "D1,NAIA",
                "region": "NJCAA Region IV", "school_id": "101,102",
            }
            return httpx.Response(202, json={"export_id": "e1", "status": "queued"})
        return httpx.Response(200, json={
            "export_id": "e1", "dataset": "teams", "format": "csv",
            "status": "succeeded", "changes_checkpoint": CHECKPOINT,
        })

    job = make_client(handler).exports.create_and_poll(
        dataset="teams", sport="soccer", division="D1,NAIA",
        region="NJCAA Region IV", school_id="101,102",
    )
    assert job.changes_checkpoint == dt.datetime(
        2026, 12, 6, 0, 12, 45, 918311, tzinfo=dt.timezone.utc
    )


def test_export_checkpoint_feeds_coach_changes():
    queries: list = []
    changes = _coach_changes_handler(queries)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/exports/e1":
            return httpx.Response(200, json={
                "export_id": "e1", "dataset": "coaches", "format": "csv",
                "status": "succeeded", "changes_checkpoint": CHECKPOINT,
            })
        return changes(request)

    client = make_client(handler)
    job = client.exports.get("e1")
    client.coaches.changes(sport="soccer", division="D1", since=job.changes_checkpoint)
    assert queries[0]["since"] == "2026-12-06T00:12:45.918311+00:00"


def test_movement_coach_ids():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "data": [{
                "id": 9, "kind": "coach", "event_type": "coach_added",
                "subject": {"name": "Sam Blake"},
                "team_id": 7, "coach_id": 70,
                "counterpart": {"team_id": 8, "coach_id": 80},
            }],
            "next_cursor": None, "has_more": False,
        })

    page = make_client(handler).movements.list(kind="coach")
    assert page.data[0].coach_id == 70
    assert page.data[0].counterpart.coach_id == 80
