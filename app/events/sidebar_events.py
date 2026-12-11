from enum import StrEnum

from fastapi_startkit.application import app

SIDEBAR_CHANGED_EVENT = "changed"


class SidebarScope(StrEnum):
    AGENTS = "agents"
    INBOX = "inbox"
    ENGINEERING_MANAGER = "engineering-manager"
    TASKS = "tasks"
    PROJECTS = "projects"

    @property
    def channel(self) -> str:
        return f"sidebar-{self.value}"


async def broadcast_sidebar_changed(scope: SidebarScope, project_id: int | None = None) -> None:
    await (
        app()
        .make("reverb.server")
        .broadcast_to_channel(
            scope.channel,
            SIDEBAR_CHANGED_EVENT,
            {"project_id": project_id},
        )
    )
