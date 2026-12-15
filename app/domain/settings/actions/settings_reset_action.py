from typing import Any

from app.domain.settings.constants.general_settings import GENERAL_SETTINGS_KEY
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
        await GlobalSettings.where("key", GENERAL_SETTINGS_KEY).delete()
        return {"general": await self.repository.current()}
