import json

from fastapi_startkit.masoniteorm import Model

from app.actions.statusline_settings_write_action import statusline_settings_file
from app.ai import ProviderCommand, providers


class Agent(Model):
    __table__ = "agents"
    __timestamps__ = False
    id: int
    flags: dict
    permissions_allow: list
    permissions_deny: list
    dangerously_skip_permissions: bool
    plan_mode: bool

    def to_command(self, system_prompt_suffix: str = "") -> str:
        # `flags` is a JSON-cast column, so the ORM returns a native dict.
        # Tolerate a raw string too, in case an uncast value slips through.
        if isinstance(self.flags, str):
            try:
                flags = json.loads(self.flags)
            except (json.JSONDecodeError, ValueError):
                flags = {}
        else:
            flags = self.flags or {}

        system_prompt = self.system_prompt or ""
        if system_prompt_suffix:
            system_prompt = system_prompt + system_prompt_suffix
        if system_prompt.strip():
            prompt_file = f"/tmp/keera-agent-{self.id}.txt"
            with open(prompt_file, "w") as f:
                f.write(system_prompt.strip())
        else:
            prompt_file = None

        # Plan mode and skip-permissions are mutually exclusive; plan mode wins.
        # Outside plan mode, honor the per-agent skip-permissions toggle.
        max_turns = None
        if flags.get("max_turns"):
            try:
                max_turns = int(flags["max_turns"])
            except (TypeError, ValueError):
                pass

        enforce_permissions = self.plan_mode or not self.dangerously_skip_permissions
        provider = providers.get(getattr(self, "provider", None) or "codex")
        thinking_level = getattr(self, "thinking_level", None)
        command = ProviderCommand(
            model=self.model,
            thinking_level=thinking_level if thinking_level in provider.thinking_levels else None,
            worktree=f"agent-{self.id}" if getattr(self, "use_worktree", True) else None,
            continue_session=getattr(self, "has_session", False),
            system_prompt_file=prompt_file,
            allowed_tools=self.permissions_allow if enforce_permissions else [],
            disallowed_tools=self.permissions_deny if enforce_permissions else [],
            skip_permissions=self.dangerously_skip_permissions and not self.plan_mode,
            permission_mode="plan" if self.plan_mode else None,
            verbose=bool(flags.get("verbose")),
            max_turns=max_turns,
            settings_file=statusline_settings_file(),
        )
        if getattr(self, "provider", None) == "gemini":
            from fastapi_startkit import Config

            from app.services.antigravity_agent import write_antigravity_rules
            from app.services.gemini_cli import gemini_cli_binary
            from app.services.gemini_settings import write_gemini_settings

            command.binary = gemini_cli_binary()
            if command.binary == "agy":
                command.rules_dir = write_antigravity_rules(self.id, prompt_file)
            else:
                command.settings_file = write_gemini_settings(
                    self.id, Config.get("fastapi.app_url"), command
                )
        return provider.build_command(command)

    @staticmethod
    def identity_suffix_for(agent_id: int) -> str:
        return (
            f"\n\n## Your identity\nYour agent ID is {agent_id}. "
            f"When other agents ask you to report back, always use this ID as `sender_agent_id` in send_message_to_agent calls."
        )

    def identity_suffix(self) -> str:
        return self.identity_suffix_for(self.id)

    def to_command_with_identity(self) -> str:
        return self.to_command(system_prompt_suffix=self.identity_suffix())
