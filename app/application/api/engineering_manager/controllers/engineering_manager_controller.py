from app.application.api.engineering_manager.requests.engineering_manager_request import (
    EngineeringManagerUpdateRequest,
)
from app.application.api.engineering_manager.resources.engineering_manager_resource import (
    EngineeringManagerResource,
)
from app.domain.agents.actions.engineering_manager_provision_action import (
    EngineeringManagerProvisionAction,
)
from app.domain.agents.actions.engineering_manager_update_action import (
    EngineeringManagerUpdateAction,
)
from app.events.sidebar_events import SidebarScope, broadcast_sidebar_changed
from app.infrastructure.services.engineering_manager_sync import EngineeringManagerDirectorySyncer
from app.infrastructure.terminal.session_stopper import TerminalSessionStopper


async def show() -> EngineeringManagerResource:
    agent = await EngineeringManagerProvisionAction.prepare().handle()
    return EngineeringManagerResource(agent)


async def update(body: EngineeringManagerUpdateRequest) -> EngineeringManagerResource:
    changes = body.model_dump(exclude_unset=True, exclude={"create_directory"})
    agent = await EngineeringManagerUpdateAction.prepare(
        changes=changes,
        create_directory=body.create_directory,
        session_stopper=TerminalSessionStopper(),
        directory_syncer=EngineeringManagerDirectorySyncer(),
    ).handle()
    await broadcast_sidebar_changed(SidebarScope.ENGINEERING_MANAGER)
    return EngineeringManagerResource(agent)
