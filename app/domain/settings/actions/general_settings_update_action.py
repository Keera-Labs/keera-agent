from typing import Any

from app.domain.settings.constants.general_settings import GENERAL_SETTINGS_KEY
from app.domain.settings.repositories.general_settings_repository import (
    GeneralSettingsRepository,
    merge_general_settings,
)
from app.domain.settings.services.global_settings_service import write_global_setting


class GeneralSettingsUpdateAction:
    def __init__(self, updates: dict[str, Any]) -> None:
        self.updates = updates
        self.repository = GeneralSettingsRepository()

    @staticmethod
    def prepare(updates: dict[str, Any]) -> "GeneralSettingsUpdateAction":
        return GeneralSettingsUpdateAction(updates)

    async def handle(self) -> dict[str, Any]:
        current = await self.repository.stored_general()
        candidate = dict(current)
        for key, value in self.updates.items():
            if key == "notify_on" and isinstance(value, dict):
                candidate["notify_on"] = {**current["notify_on"], **value}
            else:
                candidate[key] = value
        merged = merge_general_settings(candidate)
        await write_global_setting(GENERAL_SETTINGS_KEY, merged)
        return await self.repository.current()
