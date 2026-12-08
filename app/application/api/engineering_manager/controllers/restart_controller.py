from app.application.api.engineering_manager.resources.engineering_manager_resource import (
    EngineeringManagerResource,
)
from app.domain.agents.actions.engineering_manager_restart_action import (
    EngineeringManagerRestartAction,
)


async def store() -> EngineeringManagerResource:
    agent = await EngineeringManagerRestartAction.prepare().handle()
    return EngineeringManagerResource(agent)
