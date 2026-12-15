import json

from app.domain.settings.constants.keybindings import (
    KEYBINDING_DEFAULTS,
    KEYBINDINGS_SETTINGS_KEY,
    normalize_keybinding,
)
from app.models.GlobalSettings import GlobalSettings


class KeybindingsRepository:
    async def get_overrides(self) -> dict[str, str]:
        row = await GlobalSettings.where("key", KEYBINDINGS_SETTINGS_KEY).first()
        if not row:
            return {}
        try:
            raw = json.loads(row.value)
        except (TypeError, ValueError, json.JSONDecodeError):
            return {}
        if not isinstance(raw, dict):
            return {}
        overrides: dict[str, str] = {}
        for action_id, binding in raw.items():
            if action_id not in KEYBINDING_DEFAULTS or not isinstance(binding, str):
                continue
            normalized = normalize_keybinding(binding)
            if normalized is None or normalized == KEYBINDING_DEFAULTS[action_id]:
                continue
            overrides[action_id] = normalized
        return overrides
