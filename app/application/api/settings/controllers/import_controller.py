from fastapi.responses import JSONResponse

from app.application.api.settings.requests.general_settings_request import (
    SettingsImportRequest,
)
from app.domain.settings.actions.settings_import_action import SettingsImportAction


async def store(body: SettingsImportRequest) -> JSONResponse:
    result = await SettingsImportAction.prepare(body.settings).handle()
    return JSONResponse({"data": result})
