from typing import Any

from app.domain.settings.constants.general_settings import (
    EXPORTABLE_SETTINGS_KEYS,
    GENERAL_SETTINGS_KEY,
)
from app.domain.settings.repositories.general_settings_repository import (
    GeneralSettingsRepository,
    merge_general_settings,
)
from app.domain.settings.services.global_settings_service import write_global_setting


class SettingsImportAction:
    def __init__(self, settings: dict[str, Any]) -> None:
        self.settings = settings
        self.repository = GeneralSettingsRepository()

    @staticmethod
    def prepare(settings: dict[str, Any]) -> "SettingsImportAction":
        return SettingsImportAction(settings)

    async def handle(self) -> dict[str, Any]:
        imported_keys: list[str] = []
        for key, value in self.settings.items():
            if key not in EXPORTABLE_SETTINGS_KEYS:
                continue
            if key == GENERAL_SETTINGS_KEY and isinstance(value, dict):
                value = merge_general_settings(value)
            await write_global_setting(key, value)
            imported_keys.append(key)
        return {
            "imported_keys": sorted(imported_keys),
            "general": await self.repository.current(),
        }
