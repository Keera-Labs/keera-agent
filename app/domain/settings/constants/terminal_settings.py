import re

TERMINAL_SETTINGS_KEY = "terminal"

ALLOWED_SHELLS = ("zsh", "bash", "fish", "custom")
ALLOWED_EXTERNAL_TERMINALS = ("terminal", "iterm", "warp", "ghostty")

DEFAULT_PROFILES: list[dict] = [
    {"id": "zsh", "name": "zsh", "glyph": "%", "command": "/bin/zsh", "args": ["-l"]},
    {"id": "bash", "name": "bash", "glyph": "$", "command": "/bin/bash", "args": ["-l"]},
    {"id": "fish", "name": "fish", "glyph": ">", "command": "/opt/homebrew/bin/fish", "args": []},
    {
        "id": "tmux",
        "name": "tmux (shared)",
        "glyph": "t",
        "command": "tmux",
        "args": ["new", "-A", "-s", "keera"],
    },
]

BUILTIN_SHELL_COMMANDS: dict[str, tuple[str, list[str]]] = {
    "zsh": ("/bin/zsh", ["-l"]),
    "bash": ("/bin/bash", ["-l"]),
    "fish": ("/opt/homebrew/bin/fish", []),
}

DEFAULT_TERMINAL_SETTINGS: dict = {
    "default_shell": "zsh",
    "custom_shell_path": "",
    "custom_shell_args": [],
    "track_commands": True,
    "default_profile": "zsh",
    "profiles": DEFAULT_PROFILES,
    "external_terminal": "ghostty",
    "env": [],
}

PROFILE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,49}$")
ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")
SHELL_METACHAR_RE = re.compile(r"[;&|`$<>\"'\\*?\[\]{}()!#~]")
BARE_COMMAND_RE = re.compile(r"^[A-Za-z0-9._-]+$")

FORBIDDEN_ENV_KEYS = frozenset(
    {
        "LD_PRELOAD",
        "LD_LIBRARY_PATH",
        "DYLD_INSERT_LIBRARIES",
        "DYLD_LIBRARY_PATH",
        "DYLD_FRAMEWORK_PATH",
        "KEERA_AGENT_ID",
        "KEERA_AGENT_TOKEN",
    }
)

MAX_PROFILES = 50
MAX_ARGS = 32
MAX_ARG_LENGTH = 256
MAX_PATH_LENGTH = 512
MAX_PROFILE_NAME_LENGTH = 64
MAX_GLYPH_LENGTH = 4
MAX_ENV_VARS = 100
MAX_ENV_VALUE_LENGTH = 4096
