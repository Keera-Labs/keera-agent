from app.domain.settings.constants.keybindings import (
    KEYBINDING_DEFAULTS,
    KEYBINDINGS_SETTINGS_KEY,
    normalize_keybinding,
)
from app.domain.settings.exceptions import SettingsValidationError
from app.domain.settings.services.global_settings_service import write_global_setting
from app.models.GlobalSettings import GlobalSettings


class KeybindingsUpdateAction:
    def __init__(self, overrides: dict[str, str]) -> None:
        self.overrides: dict[str, str] = overrides

    @staticmethod
    def prepare(overrides: dict[str, str]) -> "KeybindingsUpdateAction":
        return KeybindingsUpdateAction(overrides)

    async def handle(self) -> dict[str, str]:
        cleaned: dict[str, str] = {}
        for action_id, binding in self.overrides.items():
            if action_id not in KEYBINDING_DEFAULTS:
                raise SettingsValidationError(f"Unknown keybinding action '{action_id}'.")
            normalized = normalize_keybinding(binding)
            if normalized is None:
                raise SettingsValidationError(
                    f"Invalid keybinding '{binding}' for action '{action_id}'."
                )
            if normalized != KEYBINDING_DEFAULTS[action_id]:
                cleaned[action_id] = normalized

        if cleaned:
            await write_global_setting(KEYBINDINGS_SETTINGS_KEY, cleaned)
        else:
            await GlobalSettings.where("key", KEYBINDINGS_SETTINGS_KEY).delete()
        return cleaned
