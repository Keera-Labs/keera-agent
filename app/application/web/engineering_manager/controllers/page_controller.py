from fastapi import Request
from fastapi_startkit.inertia.inertia import Inertia

from app.application.api.engineering_manager.resources.engineering_manager_resource import (
    EngineeringManagerResource,
)
from app.controllers.home_controller import _shared_props
from app.domain.agents.actions.engineering_manager_provision_action import (
    EngineeringManagerProvisionAction,
)


async def show(request: Request):
    agent = await EngineeringManagerProvisionAction.prepare().handle()
    return Inertia.render(
        "EngineeringManager",
        await _shared_props(engineering_manager=EngineeringManagerResource(agent).serialize()),
    )
