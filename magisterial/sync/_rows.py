# The checksum of a row, as the publisher works it out: the first 8 bytes of
# blake2b over the row as JSON, null columns left out, keys sorted, no spaces,
# dates and times in ISO 8601 (times in UTC). A part's checksum is the sum of its
# rows' as a signed 64-bit integer, so the order of rows does not matter.

from __future__ import annotations

import hashlib
import json
import math
from datetime import date, datetime, timezone
from typing import Any, Iterable, Mapping


def json_value(value: Any) -> Any:
    """A JSON value as the publisher writes it: 5000.0 is 5000."""
    if isinstance(value, float):
        if not math.isfinite(value):
            return None
        return int(value) if value.is_integer() else value
    if isinstance(value, dict):
        return {k: json_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [json_value(v) for v in value]
    return value


def _encode(value: Any) -> str:
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(type(value))


_dumps = json.JSONEncoder(ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=_encode).encode


def row_checksum(row: Mapping[str, Any]) -> int:
    body = _dumps({k: v for k, v in row.items() if v is not None})
    digest = hashlib.blake2b(body.encode("utf-8", "surrogatepass"), digest_size=8).digest()
    return int.from_bytes(digest, "big", signed=True)


def add_checksums(checksums: Iterable[int]) -> int:
    total = sum(checksums) & 0xFFFFFFFFFFFFFFFF
    return total - 0x10000000000000000 if total >= 0x8000000000000000 else total


def count(number: int, noun: str) -> str:
    """'1 row', '2,000 rows'."""
    return f"{number:,} {noun}{'' if number == 1 else 's'}"
