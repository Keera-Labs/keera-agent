import asyncio
import os
import shutil
from dataclasses import dataclass

from app.domain.settings.constants.terminal_settings import BUILTIN_SHELL_COMMANDS
from app.domain.settings.repositories.terminal_settings_repository import (
    TerminalSettingsRepository,
)

PROTECTED_AGENT_ENV_KEYS = frozenset(
    {
        "KEERA_AGENT_ID",
        "KEERA_AGENT_TOKEN",
        "CLAUDE_CONFIG_DIR",
    }
)


@dataclass(frozen=True)
class PtyLaunchConfig:
    shell: str | None
    args: list[str]
    env: dict[str, str]


def _resolve_executable_sync(command: str) -> str | None:
    if "/" in command:
        if os.path.isfile(command) and os.access(command, os.X_OK):
            return command
        return shutil.which(os.path.basename(command))
    return shutil.which(command)


def _merge_env(
    base_env: dict[str, str],
    configured_env: list[dict],
    protected_keys: frozenset[str] = frozenset(),
) -> dict[str, str]:
    merged = dict(base_env)
    for entry in configured_env:
        key = entry["key"]
        if key in protected_keys:
            continue
        merged[key] = entry["value"]
    return merged


def _find_profile(profiles: list[dict], profile_id: str) -> dict | None:
    for profile in profiles:
        if profile["id"] == profile_id:
            return profile
    return None


class TerminalLaunchService:
    def __init__(self, repository: TerminalSettingsRepository | None = None) -> None:
        self.repository = repository or TerminalSettingsRepository()

    async def resolve_shell_launch(
        self,
        base_env: dict[str, str],
        profile_id: str | None = None,
    ) -> PtyLaunchConfig:
        saved = await self.repository.find_saved()
        effective = saved if saved is not None else await self.repository.get()
        env = _merge_env(base_env, effective["env"])
        if saved is not None and effective["track_commands"]:
            env["KEERA_TRACK_COMMANDS"] = "1"

        fallback_shell = base_env.get("SHELL")
        command: str | None = None
        args: list[str] = ["-l"]

        if profile_id is not None:
            matched = _find_profile(effective["profiles"], profile_id)
            if matched is not None:
                command = matched["command"]
                args = list(matched["args"])
        elif saved is None:
            return PtyLaunchConfig(shell=fallback_shell, args=["-l"], env=env)
        elif effective["default_shell"] == "custom" and effective["custom_shell_path"]:
            command = effective["custom_shell_path"]
            args = list(effective["custom_shell_args"])
        else:
            matched = _find_profile(effective["profiles"], effective["default_profile"])
            if matched is not None:
                command = matched["command"]
                args = list(matched["args"])
            elif effective["default_shell"] in BUILTIN_SHELL_COMMANDS:
                command, default_args = BUILTIN_SHELL_COMMANDS[effective["default_shell"]]
                args = list(default_args)

        if command is None:
            return PtyLaunchConfig(shell=fallback_shell, args=["-l"], env=env)

        resolved = await asyncio.to_thread(_resolve_executable_sync, command)
        if resolved is None:
            return PtyLaunchConfig(shell=fallback_shell, args=["-l"], env=env)
        return PtyLaunchConfig(shell=resolved, args=args, env=env)

    async def resolve_agent_launch(self, base_env: dict[str, str]) -> PtyLaunchConfig:
        saved = await self.repository.find_saved()
        if saved is None:
            return PtyLaunchConfig(shell=None, args=[], env=dict(base_env))

        env = _merge_env(base_env, saved["env"], protected_keys=PROTECTED_AGENT_ENV_KEYS)

        command: str | None = None
        args: list[str] = []
        if saved["default_shell"] == "custom" and saved["custom_shell_path"]:
            command = saved["custom_shell_path"]
            args = list(saved["custom_shell_args"])
        else:
            matched = _find_profile(saved["profiles"], saved["default_shell"])
            if matched is not None:
                command = matched["command"]
                args = list(matched["args"])
            elif saved["default_shell"] in BUILTIN_SHELL_COMMANDS:
                command, default_args = BUILTIN_SHELL_COMMANDS[saved["default_shell"]]
                args = list(default_args)

        if command is None:
            return PtyLaunchConfig(shell=None, args=[], env=env)

        resolved = await asyncio.to_thread(_resolve_executable_sync, command)
        if resolved is None:
            return PtyLaunchConfig(shell=None, args=[], env=env)
        return PtyLaunchConfig(shell=resolved, args=args, env=env)
