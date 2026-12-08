from typing import Protocol


class SessionStopper(Protocol):
    async def stop(self, session_id: str | None) -> None: ...


class WorkspaceDirectorySyncer(Protocol):
    def sync(self, directory: str) -> None: ...
