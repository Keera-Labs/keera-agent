from fastapi.responses import JSONResponse

from app.domain.settings.repositories.settings_summary_repository import SettingsSummaryRepository


async def show() -> JSONResponse:
    projects = await SettingsSummaryRepository().project_override_counts()
    return JSONResponse({"data": {"projects": projects}})
