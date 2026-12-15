from fastapi.responses import JSONResponse

from app.domain.settings.repositories.general_settings_repository import (
    GeneralSettingsRepository,
)


async def show() -> JSONResponse:
    payload = await GeneralSettingsRepository().export_all()
    return JSONResponse({"data": payload})
