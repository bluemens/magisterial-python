# Webhook endpoints: register, change, test and replay the URLs events are
# delivered to. Creates, tests, replays and secret rotations are never retried
# automatically.

from __future__ import annotations

from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel

from .._pagination import AsyncPage, SyncPage
from ..types import (
    WebhookDeliveryEntry,
    WebhookDeliveryPage,
    WebhookEndpointCreated,
    WebhookEndpointDeleted,
    WebhookEndpointEntry,
    WebhookEndpointList,
    WebhookFilters,
    WebhookReplayResult,
    WebhookSecretRotated,
)

Filters = Union[WebhookFilters, Dict[str, Any]]


class _Unset:
    """Marks an argument that was not given, where None has a meaning."""

    def __repr__(self) -> str:
        return "<not given>"


_UNSET: Any = _Unset()


def _body(**fields: Any) -> Dict[str, Any]:
    return {
        key: value.model_dump(exclude_none=True) if isinstance(value, BaseModel) else value
        for key, value in fields.items()
        if value is not None
    }

class WebhookEndpoints:
    def __init__(self, client) -> None:
        self._client = client

    def list(self, *, project_id: Optional[str] = None) -> WebhookEndpointList:
        """Your endpoints, newest first. `project_id`: 'all' (default),
        'default' for endpoints in no project, or a project's id."""
        return self._client.get_model(
            "/v1/webhook-endpoints", WebhookEndpointList, project_id=project_id
        )

    def create(
        self,
        *,
        url: str,
        event_types: List[str],
        description: Optional[str] = None,
        filters: Optional[Filters] = None,
    ) -> WebhookEndpointCreated:
        """Register an https URL and the event types it receives. The signing
        secret is returned once, here: store it to verify the
        `Magisterial-Signature` header of each delivery. `filters` scopes
        events by `sport_paths` and `divisions`."""
        raw = self._client.request(
            "POST",
            "/v1/webhook-endpoints",
            json=_body(
                url=url, event_types=event_types, description=description, filters=filters
            ),
        )
        return WebhookEndpointCreated.model_validate(raw)

    def get(self, endpoint_id: str) -> WebhookEndpointEntry:
        """One of your endpoints."""
        return self._client.get_model(
            f"/v1/webhook-endpoints/{endpoint_id}", WebhookEndpointEntry
        )

    def update(
        self,
        endpoint_id: str,
        *,
        url: Optional[str] = None,
        event_types: Optional[List[str]] = None,
        description: Optional[str] = None,
        filters: Optional[Filters] = _UNSET,
        enabled: Optional[bool] = None,
    ) -> WebhookEndpointEntry:
        """Change an endpoint: only what you pass changes. `enabled=False`
        pauses deliveries and True resumes them; `filters=None` clears the
        scope."""
        body = _body(
            url=url, event_types=event_types, description=description, enabled=enabled
        )
        if filters is None:
            body["filters"] = None
        elif filters is not _UNSET:
            body.update(_body(filters=filters))
        raw = self._client.request(
            "PATCH", f"/v1/webhook-endpoints/{endpoint_id}", json=body
        )
        return WebhookEndpointEntry.model_validate(raw)

    def delete(self, endpoint_id: str) -> WebhookEndpointDeleted:
        """Delete an endpoint, its delivery history and its queued deliveries."""
        raw = self._client.request("DELETE", f"/v1/webhook-endpoints/{endpoint_id}")
        return WebhookEndpointDeleted.model_validate(raw)

    def list_deliveries(
        self,
        endpoint_id: str,
        *,
        status: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> SyncPage[WebhookDeliveryEntry]:
        """An endpoint's deliveries, newest first, with their status, attempts
        and the receiver's response status."""

        def fetch(c: Optional[str]) -> SyncPage[WebhookDeliveryEntry]:
            raw = self._client.request(
                "GET",
                f"/v1/webhook-endpoints/{endpoint_id}/deliveries",
                params={
                    "status": status,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = WebhookDeliveryPage.model_validate(raw)
            return SyncPage(parsed.data, parsed.next_cursor, bool(parsed.has_more), fetch)

        return fetch(cursor)

    def replay(
        self,
        endpoint_id: str,
        *,
        after: Union[int, str, None] = None,
        types: Optional[List[str]] = None,
        limit: Optional[int] = None,
    ) -> WebhookReplayResult:
        """Deliver again the logged events after `after` (an event's `seq` or
        a cursor) that the endpoint subscribes to, under their original ids.
        Continue with ``next_cursor`` while ``has_more`` is true. Replaying a
        range twice delivers it twice."""
        raw = self._client.request(
            "POST",
            f"/v1/webhook-endpoints/{endpoint_id}/replay",
            json=_body(after=after, types=types, limit=limit),
        )
        return WebhookReplayResult.model_validate(raw)

    def rotate_secret(
        self, endpoint_id: str, *, overlap_seconds: Optional[int] = None
    ) -> WebhookSecretRotated:
        """Mint a new signing secret, returned once. The old one stops at once
        unless `overlap_seconds` (3600, 86400 or 604800) keeps it signing
        beside the new one."""
        raw = self._client.request(
            "POST",
            f"/v1/webhook-endpoints/{endpoint_id}/rotate-secret",
            json=_body(overlap_seconds=overlap_seconds),
        )
        return WebhookSecretRotated.model_validate(raw)

    def test(
        self, endpoint_id: str, *, event_type: Optional[str] = None
    ) -> WebhookDeliveryEntry:
        """Send a sample event now: 'ping' (the default) or a type the endpoint
        subscribes to. Returns the queued delivery; read its outcome from
        ``list_deliveries``."""
        raw = self._client.request(
            "POST",
            f"/v1/webhook-endpoints/{endpoint_id}/test",
            json=_body(event_type=event_type),
        )
        return WebhookDeliveryEntry.model_validate(raw)


class AsyncWebhookEndpoints:
    def __init__(self, client) -> None:
        self._client = client

    async def list(self, *, project_id: Optional[str] = None) -> WebhookEndpointList:
        """Your endpoints, newest first. `project_id`: 'all' (default),
        'default' for endpoints in no project, or a project's id."""
        return await self._client.get_model(
            "/v1/webhook-endpoints", WebhookEndpointList, project_id=project_id
        )

    async def create(
        self,
        *,
        url: str,
        event_types: List[str],
        description: Optional[str] = None,
        filters: Optional[Filters] = None,
    ) -> WebhookEndpointCreated:
        """Register an https URL and the event types it receives. The signing
        secret is returned once, here: store it to verify the
        `Magisterial-Signature` header of each delivery. `filters` scopes
        events by `sport_paths` and `divisions`."""
        raw = await self._client.request(
            "POST",
            "/v1/webhook-endpoints",
            json=_body(
                url=url, event_types=event_types, description=description, filters=filters
            ),
        )
        return WebhookEndpointCreated.model_validate(raw)

    async def get(self, endpoint_id: str) -> WebhookEndpointEntry:
        """One of your endpoints."""
        return await self._client.get_model(
            f"/v1/webhook-endpoints/{endpoint_id}", WebhookEndpointEntry
        )

    async def update(
        self,
        endpoint_id: str,
        *,
        url: Optional[str] = None,
        event_types: Optional[List[str]] = None,
        description: Optional[str] = None,
        filters: Optional[Filters] = _UNSET,
        enabled: Optional[bool] = None,
    ) -> WebhookEndpointEntry:
        """Change an endpoint: only what you pass changes. `enabled=False`
        pauses deliveries and True resumes them; `filters=None` clears the
        scope."""
        body = _body(
            url=url, event_types=event_types, description=description, enabled=enabled
        )
        if filters is None:
            body["filters"] = None
        elif filters is not _UNSET:
            body.update(_body(filters=filters))
        raw = await self._client.request(
            "PATCH", f"/v1/webhook-endpoints/{endpoint_id}", json=body
        )
        return WebhookEndpointEntry.model_validate(raw)

    async def delete(self, endpoint_id: str) -> WebhookEndpointDeleted:
        """Delete an endpoint, its delivery history and its queued deliveries."""
        raw = await self._client.request("DELETE", f"/v1/webhook-endpoints/{endpoint_id}")
        return WebhookEndpointDeleted.model_validate(raw)

    async def list_deliveries(
        self,
        endpoint_id: str,
        *,
        status: Optional[str] = None,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> AsyncPage[WebhookDeliveryEntry]:
        """An endpoint's deliveries, newest first, with their status, attempts
        and the receiver's response status."""

        async def fetch(c: Optional[str]) -> AsyncPage[WebhookDeliveryEntry]:
            raw = await self._client.request(
                "GET",
                f"/v1/webhook-endpoints/{endpoint_id}/deliveries",
                params={
                    "status": status,
                    "limit": limit,
                    "cursor": c,
                },
            )
            parsed = WebhookDeliveryPage.model_validate(raw)
            return AsyncPage(parsed.data, parsed.next_cursor, bool(parsed.has_more), fetch)

        return await fetch(cursor)

    async def replay(
        self,
        endpoint_id: str,
        *,
        after: Union[int, str, None] = None,
        types: Optional[List[str]] = None,
        limit: Optional[int] = None,
    ) -> WebhookReplayResult:
        """Deliver again the logged events after `after` (an event's `seq` or
        a cursor) that the endpoint subscribes to, under their original ids.
        Continue with ``next_cursor`` while ``has_more`` is true. Replaying a
        range twice delivers it twice."""
        raw = await self._client.request(
            "POST",
            f"/v1/webhook-endpoints/{endpoint_id}/replay",
            json=_body(after=after, types=types, limit=limit),
        )
        return WebhookReplayResult.model_validate(raw)

    async def rotate_secret(
        self, endpoint_id: str, *, overlap_seconds: Optional[int] = None
    ) -> WebhookSecretRotated:
        """Mint a new signing secret, returned once. The old one stops at once
        unless `overlap_seconds` (3600, 86400 or 604800) keeps it signing
        beside the new one."""
        raw = await self._client.request(
            "POST",
            f"/v1/webhook-endpoints/{endpoint_id}/rotate-secret",
            json=_body(overlap_seconds=overlap_seconds),
        )
        return WebhookSecretRotated.model_validate(raw)

    async def test(
        self, endpoint_id: str, *, event_type: Optional[str] = None
    ) -> WebhookDeliveryEntry:
        """Send a sample event now: 'ping' (the default) or a type the endpoint
        subscribes to. Returns the queued delivery; read its outcome from
        ``list_deliveries``."""
        raw = await self._client.request(
            "POST",
            f"/v1/webhook-endpoints/{endpoint_id}/test",
            json=_body(event_type=event_type),
        )
        return WebhookDeliveryEntry.model_validate(raw)
