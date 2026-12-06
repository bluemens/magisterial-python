# Magisterial — official Python SDK for the Magisterial developer API.
# Docs: https://api.magisterial.ai/v1/docs   Spec: https://api.magisterial.ai/v1/openapi.json

from . import types
from ._client import AsyncMagisterial, Magisterial
from ._exceptions import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    BillingError,
    ExportPollTimeout,
    InternalServerError,
    MagisterialError,
    NotFoundError,
    PermissionDeniedError,
    QueryPollTimeout,
    RateLimitError,
    UnprocessableEntityError,
)
from ._pagination import AsyncPage, SyncPage
from ._version import __version__
from .resources.coaches import AsyncCoachChangesPage, CoachChangesPage

__all__ = [
    "Magisterial",
    "AsyncMagisterial",
    "SyncPage",
    "AsyncPage",
    "CoachChangesPage",
    "AsyncCoachChangesPage",
    "types",
    "MagisterialError",
    "APIConnectionError",
    "APITimeoutError",
    "APIStatusError",
    "BadRequestError",
    "AuthenticationError",
    "BillingError",
    "PermissionDeniedError",
    "NotFoundError",
    "UnprocessableEntityError",
    "RateLimitError",
    "InternalServerError",
    "QueryPollTimeout",
    "ExportPollTimeout",
    "__version__",
]
