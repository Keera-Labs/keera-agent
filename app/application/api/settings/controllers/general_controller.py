from fastapi.responses import JSONResponse

from app.application.api.settings.requests.general_settings_request import (
    GeneralSettingsUpdateRequest,
)
from app.domain.settings.actions.general_settings_update_action import (
    GeneralSettingsUpdateAction,
)
from app.domain.settings.repositories.general_settings_repository import (
    GeneralSettingsRepository,
)


async def show() -> JSONResponse:
    settings = await GeneralSettingsRepository().current()
    return JSONResponse({"data": settings})


async def update(body: GeneralSettingsUpdateRequest) -> JSONResponse:
    updates = body.model_dump(exclude_unset=True)
    if "notify_on" in updates and body.notify_on is not None:
        updates["notify_on"] = body.notify_on.model_dump(exclude_unset=True)
    settings = await GeneralSettingsUpdateAction.prepare(updates).handle()
    return JSONResponse({"data": settings})
