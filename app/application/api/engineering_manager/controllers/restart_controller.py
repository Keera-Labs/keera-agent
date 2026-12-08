from app.application.api.engineering_manager.resources.engineering_manager_resource import (
    EngineeringManagerResource,
)
from app.domain.agents.actions.engineering_manager_restart_action import (
    EngineeringManagerRestartAction,
)
from app.infrastructure.terminal.session_stopper import TerminalSessionStopper


async def store() -> EngineeringManagerResource:
    agent = await EngineeringManagerRestartAction.prepare(
        session_stopper=TerminalSessionStopper()
    ).handle()
    return EngineeringManagerResource(agent)
