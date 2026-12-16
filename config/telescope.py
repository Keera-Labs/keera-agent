from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from fastapi_startkit.environment import env, value
from fastapi_startkit_telescope import (
    IngestionConfig,
    PruneConfig,
    RequestIngestionConfig,
    StorageConfig,
)

NOISY_PATHS = [
    "/favicon.ico",
    "/api/claude-stopped",
    "/api/agent-hook-events",
    "/api/agent-usage-reports",
    "/api/agent-summaries",
    "/api/agent-questions",
    "/api/heartbeat/status",
]

REDACTED_HEADERS = [
    "authorization",
    "proxy-authorization",
    "cookie",
    "set-cookie",
    "x-api-key",
    "x-csrf-token",
    "x-xsrf-token",
    "x-keera-agent-id",
    "x-keera-agent-token",
    "x-hub-signature",
    "x-hub-signature-256",
]

REDACTED_PARAMETERS = [
    "password",
    "password_confirmation",
    "current_password",
    "token",
    "access_token",
    "refresh_token",
    "relay_token",
    "client_secret",
    "secret",
    "api_key",
    "apikey",
    "env",
    "headers",
    "jira_token",
    "github_token",
]


@dataclass
class TelescopeConfig:
    enabled: bool = env("TELESCOPE_ENABLED", False)
    driver: str = env("TELESCOPE_DRIVER", "database")
    path: str = env("TELESCOPE_PATH", "/telescope")
    user_resolver: Callable[[Any], str | None] | None = None
    storage: StorageConfig = field(
        default_factory=lambda: StorageConfig(
            prune=PruneConfig(
                hours=value(env("TELESCOPE_PRUNE_HOURS", 24)),
                max_entries=value(env("TELESCOPE_MAX_ENTRIES", 500)),
            )
        )
    )
    ingestion: IngestionConfig = field(
        default_factory=lambda: IngestionConfig(
            ignore_paths=list(NOISY_PATHS),
            request=RequestIngestionConfig(
                max_body_bytes=16384,
                redact_headers=list(REDACTED_HEADERS),
                redact_parameters=list(REDACTED_PARAMETERS),
            ),
        )
    )
