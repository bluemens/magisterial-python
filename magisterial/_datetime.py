"""The timestamp type of the generated models (scripts/sync-types.sh puts it
there): always timezone-aware. The API's timestamps are UTC, so one sent
without an offset is read as UTC rather than refused."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated

from pydantic import AfterValidator


def _utc_unless_told(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


UtcDatetime = Annotated[datetime, AfterValidator(_utc_unless_told)]
