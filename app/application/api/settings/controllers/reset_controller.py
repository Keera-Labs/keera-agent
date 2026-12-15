from fastapi.responses import JSONResponse

from app.domain.settings.actions.settings_reset_action import SettingsResetAction


async def store() -> JSONResponse:
    result = await SettingsResetAction.prepare().handle()
    return JSONResponse({"data": result})
