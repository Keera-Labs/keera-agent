from app.application.api.settings.requests.terminal_settings_request import (
    TerminalSettingsUpdateRequest,
)
from app.application.api.settings.resources.terminal_settings_resource import (
    TerminalSettingsResource,
)
from app.domain.settings.actions.terminal_settings_update_action import (
    TerminalSettingsUpdateAction,
)
from app.domain.settings.repositories.terminal_settings_repository import (
    TerminalSettingsRepository,
)


async def show() -> TerminalSettingsResource:
    settings = await TerminalSettingsRepository().get()
    return TerminalSettingsResource(settings)


async def update(body: TerminalSettingsUpdateRequest) -> TerminalSettingsResource:
    changes = body.model_dump(exclude_unset=True)
    updated = await TerminalSettingsUpdateAction.prepare(changes).handle()
    return TerminalSettingsResource(updated)
