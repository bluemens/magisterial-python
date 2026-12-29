# The Magisterial client core: auth, transport, retries, and JSON<->model
# plumbing shared by every resource namespace. Public entry points are
# ``Magisterial`` (sync) and ``AsyncMagisterial``.

from __future__ import annotations

import os
import random
from typing import Any, Dict, Mapping, Optional, Type, TypeVar

import httpx
from pydantic import BaseModel

from ._exceptions import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    MagisterialError,
    error_from_response,
)
from ._version import __version__

M = TypeVar("M", bound=BaseModel)

DEFAULT_BASE_URL = "https://api.magisterial.ai"
DEFAULT_TIMEOUT = 30.0
DEFAULT_MAX_RETRIES = 2

# Methods safe to retry unconditionally. POSTs are retried only when the
# caller opts in (search is a read; query/alert creates are billable).
_IDEMPOTENT_METHODS = {"GET", "DELETE"}


def _clean_params(params: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    return {k: v for k, v in (params or {}).items() if v is not None}


class _ClientConfig:
    def __init__(
        self,
        api_key: Optional[str],
        base_url: Optional[str],
        timeout: float,
        max_retries: int,
    ) -> None:
        self.api_key = api_key or os.environ.get("MAGISTERIAL_API_KEY")
        if not self.api_key:
            raise MagisterialError(
                "No API key provided. Pass api_key=... or set the "
                "MAGISTERIAL_API_KEY environment variable. Create keys at "
                "https://magisterial.ai/console/api-keys"
            )
        self.base_url = (
            base_url
            or os.environ.get("MAGISTERIAL_BASE_URL")
            or DEFAULT_BASE_URL
        ).rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries

    @property
    def headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
            "User-Agent": f"magisterial-python/{__version__}",
        }


def _retry_delay(response: Optional[httpx.Response], attempt: int) -> float:
    """Seconds to sleep before retry `attempt` (0-based), honoring Retry-After."""
    if response is not None:
        header = response.headers.get("Retry-After")
        if header:
            try:
                return max(0.0, float(header))
            except ValueError:
                pass
    # Exponential backoff with jitter: ~0.5s, ~1s, ~2s ...
    return 0.5 * (2**attempt) * (1 + random.random() * 0.25)


def _should_retry(response: httpx.Response) -> bool:
    return response.status_code == 429 or response.status_code >= 500


class Magisterial:
    """Synchronous client for the Magisterial developer API.

    >>> client = Magisterial()  # reads MAGISTERIAL_API_KEY
    >>> page = client.players.search(sport="soccer", division="D1")
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self._config = _ClientConfig(api_key, base_url, timeout, max_retries)
        self._http = http_client or httpx.Client(timeout=timeout)

        from .resources.alerts import Alerts
        from .resources.athletes import Athletes
        from .resources.coaches import Coaches
        from .resources.commitments import Commitments
        from .resources.events import Events
        from .resources.exports import Exports
        from .resources.games import Games
        from .resources.golf import Golf
        from .resources.high_schools import HighSchools
        from .resources.movements import Movements
        from .resources.persons import Persons
        from .resources.players import Players
        from .resources.portal_supply import PortalSupply
        from .resources.query import Query
        from .resources.rankings import Rankings
        from .resources.recruit_fit import RecruitFit
        from .resources.reference import Reference
        from .resources.sandbox import Sandbox
        from .resources.schools import Schools
        from .resources.swim import Swim
        from .resources.sync import Sync
        from .resources.teams import Teams
        from .resources.tennis import Tennis
        from .resources.transfers import Transfers
        from .resources.webhook_endpoints import WebhookEndpoints

        self.reference = Reference(self)
        self.players = Players(self)
        self.teams = Teams(self)
        self.coaches = Coaches(self)
        self.schools = Schools(self)
        self.persons = Persons(self)
        self.movements = Movements(self)
        self.games = Games(self)
        self.portal_supply = PortalSupply(self)
        self.recruit_fit = RecruitFit(self)
        self.query = Query(self)
        self.alerts = Alerts(self)
        self.exports = Exports(self)
        self.athletes = Athletes(self)
        self.commitments = Commitments(self)
        self.golf = Golf(self)
        self.swim = Swim(self)
        self.tennis = Tennis(self)
        self.sandbox = Sandbox(self)
        self.high_schools = HighSchools(self)
        self.transfers = Transfers(self)
        self.rankings = Rankings(self)
        self.events = Events(self)
        self.webhook_endpoints = WebhookEndpoints(self)
        self.sync = Sync(self)

    # -- transport ---------------------------------------------------------

    def request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Mapping[str, Any]] = None,
        json: Optional[Any] = None,
        retryable: Optional[bool] = None,
        timeout: Optional[float] = None,
    ) -> Any:
        """Perform a request and return decoded JSON, retrying 429/5xx and
        connection failures for idempotent (or explicitly retryable) calls.
        `timeout` (seconds) replaces the client's for this request."""
        import time

        url = self._config.base_url + path
        extra: Dict[str, Any] = {} if timeout is None else {"timeout": timeout}
        can_retry = (
            method in _IDEMPOTENT_METHODS if retryable is None else retryable
        )
        attempts = self._config.max_retries + 1 if can_retry else 1
        last_exc: Optional[Exception] = None

        for attempt in range(attempts):
            try:
                response = self._http.request(
                    method,
                    url,
                    params=_clean_params(params),
                    json=json,
                    headers=self._config.headers,
                    **extra,
                )
            except httpx.TimeoutException as exc:
                last_exc = APITimeoutError()
                last_exc.__cause__ = exc
                response = None
            except httpx.HTTPError as exc:
                last_exc = APIConnectionError(str(exc) or "Connection error.")
                last_exc.__cause__ = exc
                response = None

            if response is not None:
                if response.status_code < 400:
                    return response.json()
                last_exc = error_from_response(response)
                if not (attempt < attempts - 1 and _should_retry(response)):
                    raise last_exc
            elif attempt >= attempts - 1:
                raise last_exc  # type: ignore[misc]

            time.sleep(
                _retry_delay(
                    getattr(last_exc, "response", None)
                    if isinstance(last_exc, APIStatusError)
                    else None,
                    attempt,
                )
            )

        raise last_exc  # type: ignore[misc]  # unreachable, defensive

    def get_model(self, path: str, model: Type[M], **params: Any) -> M:
        return model.model_validate(self.request("GET", path, params=params))

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "Magisterial":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


class AsyncMagisterial:
    """Asynchronous client for the Magisterial developer API.

    >>> client = AsyncMagisterial()
    >>> page = await client.players.search(sport="soccer", division="D1")
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self._config = _ClientConfig(api_key, base_url, timeout, max_retries)
        self._http = http_client or httpx.AsyncClient(timeout=timeout)

        from .resources.alerts import AsyncAlerts
        from .resources.athletes import AsyncAthletes
        from .resources.coaches import AsyncCoaches
        from .resources.commitments import AsyncCommitments
        from .resources.events import AsyncEvents
        from .resources.exports import AsyncExports
        from .resources.games import AsyncGames
        from .resources.golf import AsyncGolf
        from .resources.high_schools import AsyncHighSchools
        from .resources.movements import AsyncMovements
        from .resources.persons import AsyncPersons
        from .resources.players import AsyncPlayers
        from .resources.portal_supply import AsyncPortalSupply
        from .resources.query import AsyncQuery
        from .resources.rankings import AsyncRankings
        from .resources.recruit_fit import AsyncRecruitFit
        from .resources.reference import AsyncReference
        from .resources.sandbox import AsyncSandbox
        from .resources.schools import AsyncSchools
        from .resources.swim import AsyncSwim
        from .resources.sync import AsyncSync
        from .resources.teams import AsyncTeams
        from .resources.tennis import AsyncTennis
        from .resources.transfers import AsyncTransfers
        from .resources.webhook_endpoints import AsyncWebhookEndpoints

        self.reference = AsyncReference(self)
        self.players = AsyncPlayers(self)
        self.teams = AsyncTeams(self)
        self.coaches = AsyncCoaches(self)
        self.schools = AsyncSchools(self)
        self.persons = AsyncPersons(self)
        self.movements = AsyncMovements(self)
        self.games = AsyncGames(self)
        self.portal_supply = AsyncPortalSupply(self)
        self.recruit_fit = AsyncRecruitFit(self)
        self.query = AsyncQuery(self)
        self.alerts = AsyncAlerts(self)
        self.exports = AsyncExports(self)
        self.athletes = AsyncAthletes(self)
        self.commitments = AsyncCommitments(self)
        self.golf = AsyncGolf(self)
        self.swim = AsyncSwim(self)
        self.tennis = AsyncTennis(self)
        self.sandbox = AsyncSandbox(self)
        self.high_schools = AsyncHighSchools(self)
        self.transfers = AsyncTransfers(self)
        self.rankings = AsyncRankings(self)
        self.events = AsyncEvents(self)
        self.webhook_endpoints = AsyncWebhookEndpoints(self)
        self.sync = AsyncSync(self)

    # -- transport ---------------------------------------------------------

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Mapping[str, Any]] = None,
        json: Optional[Any] = None,
        retryable: Optional[bool] = None,
        timeout: Optional[float] = None,
    ) -> Any:
        import asyncio

        url = self._config.base_url + path
        extra: Dict[str, Any] = {} if timeout is None else {"timeout": timeout}
        can_retry = (
            method in _IDEMPOTENT_METHODS if retryable is None else retryable
        )
        attempts = self._config.max_retries + 1 if can_retry else 1
        last_exc: Optional[Exception] = None

        for attempt in range(attempts):
            try:
                response = await self._http.request(
                    method,
                    url,
                    params=_clean_params(params),
                    json=json,
                    headers=self._config.headers,
                    **extra,
                )
            except httpx.TimeoutException as exc:
                last_exc = APITimeoutError()
                last_exc.__cause__ = exc
                response = None
            except httpx.HTTPError as exc:
                last_exc = APIConnectionError(str(exc) or "Connection error.")
                last_exc.__cause__ = exc
                response = None

            if response is not None:
                if response.status_code < 400:
                    return response.json()
                last_exc = error_from_response(response)
                if not (attempt < attempts - 1 and _should_retry(response)):
                    raise last_exc
            elif attempt >= attempts - 1:
                raise last_exc  # type: ignore[misc]

            await asyncio.sleep(
                _retry_delay(
                    getattr(last_exc, "response", None)
                    if isinstance(last_exc, APIStatusError)
                    else None,
                    attempt,
                )
            )

        raise last_exc  # type: ignore[misc]  # unreachable, defensive

    async def get_model(self, path: str, model: Type[M], **params: Any) -> M:
        return model.model_validate(
            await self.request("GET", path, params=params)
        )

    async def close(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> "AsyncMagisterial":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.close()
