from typing import Any

from app.domain.settings.repositories.general_settings_repository import (
    GeneralSettingsRepository,
)
from app.models.GlobalSettings import GlobalSettings


class SettingsResetAction:
    def __init__(self) -> None:
        self.repository = GeneralSettingsRepository()

    @staticmethod
    def prepare() -> "SettingsResetAction":
        return SettingsResetAction()

    async def handle(self) -> dict[str, Any]:
        rows = await GlobalSettings.all()
        for row in rows:
            await GlobalSettings.where("key", row.key).delete()
        return {"general": await self.repository.current()}
