from dataclasses import dataclass, field
from typing import Any, Dict

from fastapi_startkit.environment import env, value

from app.infrastructure.database.pooled_sqlite_config import PooledSQLiteConfig


@dataclass
class DatabaseConfig:
    default: str = env("DB_CONNECTION", "sqlite")

    connections: Dict[str, Dict[str, Any]] = field(
        default_factory=lambda: {
            "sqlite": PooledSQLiteConfig(
                driver="sqlite",
                url=value(env("DB_URL", "sqlite+aiosqlite:///storage/keera.db")),
                database=value(env("DB_DATABASE", "storage/keera.db")),
                options=None,
            ),
        }
    )

    migrations: Dict[str, Dict[str, Any]] = field(
        default_factory=lambda: {
            "table": "migrations",
            "directory": "databases/migrations",
        }
    )
