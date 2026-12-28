from typing import Any

from fastapi_startkit.masoniteorm import SQLiteConfig
from sqlalchemy.pool import AsyncAdaptedQueuePool

LOCK_TIMEOUT_SECONDS = 15


def _enable_concurrent_access(dbapi_connection: Any, _record: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()


class PooledSQLiteConfig(SQLiteConfig):
    def engine_options(self) -> dict[str, Any]:
        return {
            **super().engine_options(),
            "connect_args": {"check_same_thread": False, "timeout": LOCK_TIMEOUT_SECONDS},
            "poolclass": AsyncAdaptedQueuePool,
            "pool_events": [(_enable_concurrent_access, "connect")],
        }
