from pathlib import PurePosixPath

from app.domain.settings.constants.terminal_settings import (
    ALLOWED_EXTERNAL_TERMINALS,
    ALLOWED_SHELLS,
    BARE_COMMAND_RE,
    CONTROL_CHAR_RE,
    ENV_KEY_RE,
    FORBIDDEN_ENV_KEYS,
    MAX_ARG_LENGTH,
    MAX_ARGS,
    MAX_ENV_VALUE_LENGTH,
    MAX_ENV_VARS,
    MAX_GLYPH_LENGTH,
    MAX_PATH_LENGTH,
    MAX_PROFILE_NAME_LENGTH,
    MAX_PROFILES,
    PROFILE_ID_RE,
    SHELL_METACHAR_RE,
)
from app.domain.settings.exceptions import TerminalSettingsValidationError


def _fail(field: str, message: str) -> None:
    raise TerminalSettingsValidationError(message, {field: message})


def _ensure_no_control_chars(value: str, field: str) -> None:
    if CONTROL_CHAR_RE.search(value):
        _fail(field, f"{field} must not contain control characters or null bytes.")


def validate_command_path(value: str, field: str, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        _fail(field, f"{field} must be a string.")
    _ensure_no_control_chars(value, field)
    if value != value.strip():
        _fail(field, f"{field} must not have leading or trailing whitespace.")
    if not value:
        if allow_empty:
            return ""
        _fail(field, f"{field} is required.")
    if len(value) > MAX_PATH_LENGTH:
        _fail(field, f"{field} must be at most {MAX_PATH_LENGTH} characters.")
    if any(ch.isspace() for ch in value) or SHELL_METACHAR_RE.search(value):
        _fail(field, f"{field} contains invalid characters.")
    if "/" in value:
        if not value.startswith("/"):
            _fail(field, f"{field} must be an absolute path or bare executable name.")
        if ".." in PurePosixPath(value).parts:
            _fail(field, f"{field} must not contain parent directory segments.")
    elif not BARE_COMMAND_RE.match(value):
        _fail(field, f"{field} must be an absolute path or bare executable name.")
    return value


def validate_args(args: list, field: str) -> list[str]:
    if not isinstance(args, list):
        _fail(field, f"{field} must be a list of strings.")
    if len(args) > MAX_ARGS:
        _fail(field, f"{field} may contain at most {MAX_ARGS} arguments.")
    validated: list[str] = []
    for index, arg in enumerate(args):
        if not isinstance(arg, str):
            _fail(f"{field}.{index}", "Arguments must be strings.")
        _ensure_no_control_chars(arg, f"{field}.{index}")
        if len(arg) > MAX_ARG_LENGTH:
            _fail(
                f"{field}.{index}",
                f"Each argument must be at most {MAX_ARG_LENGTH} characters.",
            )
        validated.append(arg)
    return validated


def validate_profiles(profiles: list) -> list[dict]:
    if not isinstance(profiles, list) or not profiles:
        _fail("profiles", "At least one terminal profile is required.")
    if len(profiles) > MAX_PROFILES:
        _fail("profiles", f"At most {MAX_PROFILES} profiles are allowed.")
    seen_ids: set[str] = set()
    validated: list[dict] = []
    for index, profile in enumerate(profiles):
        if not isinstance(profile, dict):
            _fail(f"profiles.{index}", "Profile must be an object.")
        profile_id = profile.get("id")
        if not isinstance(profile_id, str) or not PROFILE_ID_RE.match(profile_id):
            _fail(
                f"profiles.{index}.id",
                "Profile id must start with a letter or digit and contain only lowercase letters, digits, '-' or '_'.",
            )
        if profile_id in seen_ids:
            _fail(f"profiles.{index}.id", f"Duplicate profile id '{profile_id}'.")
        seen_ids.add(profile_id)

        raw_name = profile.get("name")
        if not isinstance(raw_name, str):
            _fail(f"profiles.{index}.name", "Profile name is required.")
        _ensure_no_control_chars(raw_name, f"profiles.{index}.name")
        name = raw_name.strip()
        if not name or len(name) > MAX_PROFILE_NAME_LENGTH:
            _fail(
                f"profiles.{index}.name",
                f"Profile name must be between 1 and {MAX_PROFILE_NAME_LENGTH} characters.",
            )

        raw_glyph = profile.get("glyph")
        if not isinstance(raw_glyph, str):
            _fail(f"profiles.{index}.glyph", "Profile glyph is required.")
        _ensure_no_control_chars(raw_glyph, f"profiles.{index}.glyph")
        glyph = raw_glyph.strip()
        if not glyph or len(glyph) > MAX_GLYPH_LENGTH:
            _fail(
                f"profiles.{index}.glyph",
                f"Profile glyph must be between 1 and {MAX_GLYPH_LENGTH} characters.",
            )

        command = validate_command_path(
            profile.get("command"), f"profiles.{index}.command", allow_empty=False
        )
        args = validate_args(profile.get("args", []), f"profiles.{index}.args")
        validated.append(
            {
                "id": profile_id,
                "name": name,
                "glyph": glyph,
                "command": command,
                "args": args,
            }
        )
    return validated


def validate_env_vars(env_vars: list) -> list[dict]:
    if not isinstance(env_vars, list):
        _fail("env", "Environment variables must be a list.")
    if len(env_vars) > MAX_ENV_VARS:
        _fail("env", f"At most {MAX_ENV_VARS} environment variables are allowed.")
    seen_keys: set[str] = set()
    validated: list[dict] = []
    for index, entry in enumerate(env_vars):
        if not isinstance(entry, dict):
            _fail(f"env.{index}", "Environment variable entry must be an object.")
        key = entry.get("key")
        if not isinstance(key, str) or not ENV_KEY_RE.match(key):
            _fail(
                f"env.{index}.key",
                "Environment variable name must match [A-Za-z_][A-Za-z0-9_]*.",
            )
        if key in FORBIDDEN_ENV_KEYS:
            _fail(f"env.{index}.key", f"Environment variable '{key}' is reserved.")
        if key in seen_keys:
            _fail(f"env.{index}.key", f"Duplicate environment variable '{key}'.")
        seen_keys.add(key)

        value = entry.get("value")
        if not isinstance(value, str):
            _fail(f"env.{index}.value", "Environment variable value must be a string.")
        _ensure_no_control_chars(value, f"env.{index}.value")
        if len(value) > MAX_ENV_VALUE_LENGTH:
            _fail(
                f"env.{index}.value",
                f"Environment variable value must be at most {MAX_ENV_VALUE_LENGTH} characters.",
            )
        validated.append({"key": key, "value": value})
    return validated


def validate_terminal_settings(settings: dict) -> dict:
    default_shell = settings.get("default_shell")
    if default_shell not in ALLOWED_SHELLS:
        _fail(
            "default_shell",
            f"default_shell must be one of: {', '.join(ALLOWED_SHELLS)}.",
        )

    custom_shell_path = validate_command_path(
        settings.get("custom_shell_path", ""),
        "custom_shell_path",
        allow_empty=default_shell != "custom",
    )
    custom_shell_args = validate_args(settings.get("custom_shell_args", []), "custom_shell_args")

    track_commands = settings.get("track_commands")
    if not isinstance(track_commands, bool):
        _fail("track_commands", "track_commands must be a boolean.")

    profiles = validate_profiles(settings.get("profiles"))
    default_profile = settings.get("default_profile")
    profile_ids = {profile["id"] for profile in profiles}
    if not isinstance(default_profile, str) or default_profile not in profile_ids:
        _fail("default_profile", "default_profile must match one of the configured profiles.")

    external_terminal = settings.get("external_terminal")
    if external_terminal not in ALLOWED_EXTERNAL_TERMINALS:
        _fail(
            "external_terminal",
            f"external_terminal must be one of: {', '.join(ALLOWED_EXTERNAL_TERMINALS)}.",
        )

    env_vars = validate_env_vars(settings.get("env", []))

    return {
        "default_shell": default_shell,
        "custom_shell_path": custom_shell_path,
        "custom_shell_args": custom_shell_args,
        "track_commands": track_commands,
        "default_profile": default_profile,
        "profiles": profiles,
        "external_terminal": external_terminal,
        "env": env_vars,
    }
