"""Every operation in the vendored openapi.json has an SDK method, and every
query parameter and request-body field of it reaches the wire under its spec
name, through both the sync and the async client.

`scripts/sync-types.sh` refreshes openapi.json, so a /v1 change that adds an
operation or a parameter fails this test until the SDK takes it.
"""

from __future__ import annotations

import asyncio
import inspect
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

import httpx
import pytest

from magisterial import AsyncMagisterial, Magisterial

SPEC = json.loads((Path(__file__).resolve().parents[1] / "openapi.json").read_text())
SCHEMAS = SPEC["components"]["schemas"]

# operationId -> "resource.method" on the client.
METHODS: Dict[str, str] = {
    "create_alert": "alerts.create",
    "create_export": "exports.create",
    "create_managed_athlete": "athletes.create",
    "create_query": "query.create",
    "create_sandbox_event": "sandbox.create_event",
    "create_webhook_endpoint": "webhook_endpoints.create",
    "delete_alert": "alerts.delete",
    "delete_webhook_endpoint": "webhook_endpoints.delete",
    "get_coach": "coaches.get",
    "get_commitment": "commitments.get",
    "get_coverage": "reference.coverage",
    "get_eligibility_rules": "reference.eligibility_rules",
    "get_event": "events.get",
    "get_export": "exports.get",
    "get_filter_catalog": "reference.filter_catalog",
    "get_game": "games.get",
    "get_game_completeness": "reference.game_completeness",
    "get_golf_tournament": "golf.get_tournament",
    "get_high_school": "high_schools.get",
    "get_managed_athlete": "athletes.get",
    "get_person": "persons.get",
    "get_player": "players.get",
    "get_player_seasons": "players.seasons",
    "get_player_times": "players.times",
    "get_query_run": "query.get",
    "get_ranking": "rankings.get",
    "get_school": "schools.get",
    "get_sync_snapshot": "sync.snapshot",
    "get_sync_sports": "sync.sports",
    "get_swim_meet": "swim.get_meet",
    "get_team": "teams.get",
    "get_team_coaches": "teams.coaches",
    "get_team_postseason": "teams.postseason",
    "get_team_rankings": "teams.rankings",
    "get_team_roster": "teams.roster",
    "get_webhook_endpoint": "webhook_endpoints.get",
    "list_alert_matches": "alerts.matches",
    "list_alerts": "alerts.list",
    "list_coach_changes": "coaches.changes",
    "list_commitment_changes": "commitments.changes",
    "list_commitment_sources": "commitments.sources",
    "list_commitments": "commitments.list",
    "list_conferences": "reference.conferences",
    "list_divisions": "reference.divisions",
    "list_events": "events.list",
    "list_exports": "exports.list",
    "list_games": "games.list",
    "list_golf_ratings": "golf.list_ratings",
    "list_golf_tournaments": "golf.list_tournaments",
    "list_high_schools": "high_schools.list",
    "list_ita_ranking_releases": "tennis.list_ita_ranking_releases",
    "list_ita_rankings": "tennis.list_ita_rankings",
    "list_managed_athlete_access": "athletes.list_access",
    "list_managed_athletes": "athletes.list",
    "list_movement_changes": "movements.changes",
    "list_movements": "movements.list",
    "list_person_transfers": "persons.transfers",
    "list_portal_supply": "portal_supply.list",
    "list_portal_supply_changes": "portal_supply.changes",
    "list_ranking_releases": "rankings.list_releases",
    "list_regions": "reference.regions",
    "list_schools": "schools.list",
    "list_sports": "reference.sports",
    "list_swim_meet_results": "swim.list_meet_results",
    "list_swim_meets": "swim.list_meets",
    "list_sync_changes": "sync.changes",
    "list_sync_tables": "sync.tables",
    "list_teams": "teams.list",
    "list_tennis_matches": "tennis.list_matches",
    "list_transfers": "transfers.list",
    "list_webhook_deliveries": "webhook_endpoints.list_deliveries",
    "list_webhook_endpoints": "webhook_endpoints.list",
    "replay_webhook_endpoint": "webhook_endpoints.replay",
    "resend_managed_athlete_invite": "athletes.resend_invite",
    "resolve_school": "schools.resolve",
    "revoke_managed_athlete": "athletes.revoke",
    "rotate_webhook_endpoint_secret": "webhook_endpoints.rotate_secret",
    "score_recruit_fit": "recruit_fit.score",
    "search_players": "players.search",
    "set_sync_sports": "sync.set_sports",
    "test_webhook_endpoint": "webhook_endpoints.test",
    "update_webhook_endpoint": "webhook_endpoints.update",
}


def _operations() -> Dict[str, Tuple[str, str, Dict[str, Any]]]:
    ops = {}
    for path, item in SPEC["paths"].items():
        for method, op in item.items():
            if isinstance(op, dict) and "operationId" in op:
                ops[op["operationId"]] = (method.upper(), path, op)
    return ops


OPERATIONS = _operations()


def _resolve(schema: Dict[str, Any]) -> Dict[str, Any]:
    while "$ref" in schema:
        schema = SCHEMAS[schema["$ref"].rsplit("/", 1)[-1]]
    return schema


def _sample(schema: Dict[str, Any]) -> Any:
    """A value of the schema's type (the first non-null branch of a union)."""
    schema = _resolve(schema)
    if "anyOf" in schema:
        branches = [b for b in schema["anyOf"] if b.get("type") != "null"]
        return _sample(branches[0])
    if "enum" in schema:
        return schema["enum"][0]
    kind = schema.get("type")
    if kind == "array":
        return [_sample(schema.get("items", {}))]
    if kind == "object":
        props = schema.get("properties", {})
        return {k: _sample(props[k]) for k in schema.get("required", [])}
    return {"integer": 7, "number": 0.5, "boolean": True}.get(kind, "x")


def _call_for(operation_id: str) -> Tuple[List[int], Dict[str, Any], set, set, str, str]:
    """Positional path ids, keyword arguments, and the query keys, body keys,
    HTTP method and path the request must carry."""
    method, path, op = OPERATIONS[operation_id]
    args: List[int] = []
    kwargs: Dict[str, Any] = {}
    query: set = set()
    for i, param in enumerate(op.get("parameters", [])):
        if param["in"] == "path":
            value = 1000 + i
            args.append(value)
            path = path.replace("{" + param["name"] + "}", str(value))
        elif param["in"] == "query":
            kwargs[param["name"]] = _sample(param.get("schema", {}))
            query.add(param["name"])
    body: set = set()
    if "requestBody" in op:
        schema = _resolve(op["requestBody"]["content"]["application/json"]["schema"])
        for name, prop in schema.get("properties", {}).items():
            kwargs[name] = _sample(prop)
            body.add(name)
    return args, kwargs, query, body, method, path


class _Sent(Exception):
    """Raised by the transport once the request is recorded."""


def _recorder(seen: List[httpx.Request]):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        raise _Sent()

    return handler


def _resolve_method(client: Any, dotted: str) -> Any:
    resource, name = dotted.split(".")
    return getattr(getattr(client, resource), name)


def _check(operation_id: str, request: httpx.Request, query: set, body: set, method: str, path: str) -> None:
    assert request.method == method, operation_id
    assert request.url.path == path, operation_id
    sent_query = set(request.url.params.keys())
    assert sent_query == query, (
        f"{operation_id}: missing {sorted(query - sent_query)}, "
        f"not in the spec {sorted(sent_query - query)}"
    )
    sent_body = set(json.loads(request.content).keys()) if request.content else set()
    assert sent_body == body, (
        f"{operation_id}: missing {sorted(body - sent_body)}, "
        f"not in the spec {sorted(sent_body - body)}"
    )


def test_every_operation_has_a_method():
    assert set(METHODS) == set(OPERATIONS), (
        f"no SDK method: {sorted(set(OPERATIONS) - set(METHODS))}; "
        f"gone from the spec: {sorted(set(METHODS) - set(OPERATIONS))}"
    )


@pytest.mark.parametrize("operation_id", sorted(METHODS))
def test_sync_method_sends_every_parameter(operation_id: str):
    seen: List[httpx.Request] = []
    client = Magisterial(
        api_key="mag_test_x",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(_recorder(seen))),
    )
    args, kwargs, query, body, method, path = _call_for(operation_id)
    with pytest.raises(_Sent):
        _resolve_method(client, METHODS[operation_id])(*args, **kwargs)
    _check(operation_id, seen[0], query, body, method, path)


@pytest.mark.parametrize("operation_id", sorted(METHODS))
def test_async_method_sends_every_parameter(operation_id: str):
    seen: List[httpx.Request] = []
    client = AsyncMagisterial(
        api_key="mag_test_x",
        max_retries=0,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(_recorder(seen))),
    )
    args, kwargs, query, body, method, path = _call_for(operation_id)
    with pytest.raises(_Sent):
        asyncio.run(_resolve_method(client, METHODS[operation_id])(*args, **kwargs))
    _check(operation_id, seen[0], query, body, method, path)


@pytest.mark.parametrize("client_class", [Magisterial, AsyncMagisterial])
@pytest.mark.parametrize("operation_id", sorted(METHODS))
def test_method_requires_only_what_the_spec_requires(operation_id: str, client_class: Any):
    """A parameter the API made optional is optional in the SDK too."""
    _, _, op = OPERATIONS[operation_id]
    required = {p["name"] for p in op.get("parameters", []) if p.get("required")}
    if "requestBody" in op:
        schema = _resolve(op["requestBody"]["content"]["application/json"]["schema"])
        required |= set(schema.get("required", []))
    method = _resolve_method(client_class(api_key="mag_test_x"), METHODS[operation_id])
    demanded = {
        p.name
        for p in inspect.signature(method).parameters.values()
        if p.kind is p.KEYWORD_ONLY and p.default is p.empty
    }
    assert demanded <= required, f"{operation_id}: {sorted(demanded - required)}"
