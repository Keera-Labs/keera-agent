from app.domain.settings.constants.terminal_settings import TERMINAL_SETTINGS_KEY
from app.domain.settings.exceptions import TerminalSettingsValidationError
from app.domain.settings.repositories.terminal_settings_repository import (
    TerminalSettingsRepository,
)
from app.domain.settings.services.global_settings_service import write_global_setting
from app.domain.settings.services.terminal_settings_validator import validate_terminal_settings


class TerminalSettingsUpdateAction:
    def __init__(self, changes: dict) -> None:
        self.changes: dict = changes
        self.repository: TerminalSettingsRepository = TerminalSettingsRepository()

    @staticmethod
    def prepare(changes: dict) -> "TerminalSettingsUpdateAction":
        return TerminalSettingsUpdateAction(changes)

    async def handle(self) -> dict:
        for key, value in self.changes.items():
            if value is None:
                message = f"{key} must not be null."
                raise TerminalSettingsValidationError(message, {key: message})
        current = await self.repository.get()
        merged = {**current, **self.changes}
        validated = validate_terminal_settings(merged)
        await write_global_setting(TERMINAL_SETTINGS_KEY, validated)
        return validated
