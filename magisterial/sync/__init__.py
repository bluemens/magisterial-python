"""magisterial Sync: a copy of the dataset, kept current.

``PostgresSync`` keeps it in a Postgres database (what ``magisterial sync``
runs). ``Feed`` hands you the same rows and changes to put anywhere else.

Needs the extra packages: ``pip install "magisterial[sync]"``.
"""

try:
    import pyarrow as _pyarrow  # noqa: F401
except ImportError as exc:  # pragma: no cover
    raise ImportError('magisterial.sync needs extra packages: pip install "magisterial[sync]"') from exc

from ._feed import Change, Feed, Part, SyncError, Table, Version, VersionExpired
from ._postgres import AnotherSyncRunning, Mismatch, PostgresSync, Settings

__all__ = [
    "AnotherSyncRunning",
    "Change",
    "Feed",
    "Mismatch",
    "Part",
    "PostgresSync",
    "Settings",
    "SyncError",
    "Table",
    "Version",
    "VersionExpired",
]
