import re

KEYBINDINGS_SETTINGS_KEY = "keybindings"

KEYBINDING_MODIFIERS: tuple[str, ...] = ("⌃", "⌥", "⇧", "⌘")
KEYBINDING_MODIFIER_SET: frozenset[str] = frozenset(KEYBINDING_MODIFIERS)

KEYBINDING_NAMED_KEYS: frozenset[str] = frozenset(
    {
        "↵",
        "↑",
        "↓",
        "←",
        "→",
        "Space",
        "Tab",
        "⌫",
        "Delete",
        "Home",
        "End",
        "PageUp",
        "PageDown",
        "1…9",
    }
)

FUNCTION_KEY_PATTERN = re.compile(r"^F(?:[1-9]|1[0-9]|2[0-4])$")

KEYBINDING_DEFAULTS: dict[str, str] = {
    "palette": "⌘ K",
    "settings": "⌘ ,",
    "files": "⌘ P",
    "left": "⌘ B",
    "right": "⌥ ⌘ B",
    "inbox": "⌘ I",
    "tasks": "⌘ ⇧ T",
    "newAgent": "⌘ N",
    "newTask": "⌘ ⇧ N",
    "send": "⌘ ↵",
    "stop": "⌘ .",
    "plan": "⇧ Tab",
    "jump": "⌘ 1…9",
    "next": "⌃ Tab",
    "prev": "⌃ ⇧ Tab",
    "changes": "⌘ ⇧ G",
    "explorer": "⌘ ⇧ E",
    "term": "⌃ `",
    "cmds": "⌘ ⇧ R",
    "wt": "⌥ ⌘ W",
    "nextChange": "⌥ ↓",
    "prevChange": "⌥ ↑",
    "sendSel": "⌘ L",
    "openFile": "⌘ ↓",
}


def is_valid_key_token(token: str) -> bool:
    if token in KEYBINDING_MODIFIER_SET:
        return False
    if token in KEYBINDING_NAMED_KEYS:
        return True
    if FUNCTION_KEY_PATTERN.match(token):
        return True
    return len(token) == 1 and token.isprintable() and not token.isspace()


def normalize_keybinding(raw: str) -> str | None:
    if not isinstance(raw, str):
        return None
    stripped = raw.strip()
    if not stripped or len(stripped) > 64:
        return None
    tokens = stripped.split()
    if not tokens:
        return None
    *modifiers, key = tokens
    seen_modifiers: set[str] = set()
    for modifier in modifiers:
        if modifier not in KEYBINDING_MODIFIER_SET or modifier in seen_modifiers:
            return None
        seen_modifiers.add(modifier)
    if not is_valid_key_token(key):
        return None
    normalized_key = key.upper() if len(key) == 1 and key.isascii() and key.isalpha() else key
    return " ".join([*modifiers, normalized_key])
