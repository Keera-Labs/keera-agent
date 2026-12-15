from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class SyncableMcpServer:
    name: str
    transport: str
    command: str | None
    args: list[str]
    url: str | None
    env: dict[str, str]
    enabled: bool
    providers: list[str]


class McpConfigWriter(Protocol):
    def sync_project_claude(
        self,
        directory: str | Path,
        servers: list[SyncableMcpServer],
        managed_names: set[str],
    ) -> bool: ...

    def sync_codex(
        self,
        servers: list[SyncableMcpServer],
        managed_names: set[str],
    ) -> bool: ...

    def sync_gemini(
        self,
        servers: list[SyncableMcpServer],
        managed_names: set[str],
    ) -> bool: ...
