from fastapi.responses import JSONResponse

from app.application.api.settings.requests.keybindings_request import KeybindingsUpdateRequest
from app.domain.settings.actions.keybindings_update_action import KeybindingsUpdateAction
from app.domain.settings.repositories.keybindings_repository import KeybindingsRepository


async def show() -> JSONResponse:
    overrides = await KeybindingsRepository().get_overrides()
    return JSONResponse({"data": {"overrides": overrides}})


async def update(body: KeybindingsUpdateRequest) -> JSONResponse:
    overrides = await KeybindingsUpdateAction.prepare(body.overrides).handle()
    return JSONResponse({"data": {"overrides": overrides}})
