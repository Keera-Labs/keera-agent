import copy
import json

from app.domain.settings.constants.terminal_settings import (
    DEFAULT_TERMINAL_SETTINGS,
    TERMINAL_SETTINGS_KEY,
)
from app.domain.settings.exceptions import TerminalSettingsValidationError
from app.domain.settings.services.terminal_settings_validator import validate_terminal_settings
from app.models.GlobalSettings import GlobalSettings


class TerminalSettingsRepository:
    async def find_saved(self) -> dict | None:
        row = await GlobalSettings.where("key", TERMINAL_SETTINGS_KEY).first()
        if not row:
            return None
        try:
            raw = json.loads(row.value)
        except (TypeError, ValueError):
            return None
        if not isinstance(raw, dict):
            return None
        merged = {**copy.deepcopy(DEFAULT_TERMINAL_SETTINGS), **raw}
        try:
            return validate_terminal_settings(merged)
        except TerminalSettingsValidationError:
            return None

    async def get(self) -> dict:
        saved = await self.find_saved()
        if saved is not None:
            return saved
        return copy.deepcopy(DEFAULT_TERMINAL_SETTINGS)
