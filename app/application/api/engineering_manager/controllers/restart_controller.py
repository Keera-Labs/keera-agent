from app.application.api.engineering_manager.resources.engineering_manager_resource import (
    EngineeringManagerResource,
)
from app.domain.agents.actions.engineering_manager_restart_action import (
    EngineeringManagerRestartAction,
)
from app.events.sidebar_events import SidebarScope, broadcast_sidebar_changed
from app.infrastructure.terminal.session_stopper import TerminalSessionStopper


async def store() -> EngineeringManagerResource:
    agent = await EngineeringManagerRestartAction.prepare(
        session_stopper=TerminalSessionStopper()
    ).handle()
    await broadcast_sidebar_changed(SidebarScope.ENGINEERING_MANAGER)
    return EngineeringManagerResource(agent)
