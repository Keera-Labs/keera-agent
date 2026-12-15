import shlex

from app.ai.provider import Provider, ProviderCommand


class CodexProvider(Provider):
    slug = "codex"
    display_name = "Codex"
    default_models = ("gpt-5.6-luna", "gpt-5.6-terra", "gpt-5.6-sol")
    thinking_levels = ("none", "low", "medium", "high", "xhigh", "max")
    default_config_dir = "~/.codex"
    cli_binaries = ("codex",)
    cli_label = "codex CLI"

    def build_command(self, command: ProviderCommand) -> str:
        # The update prompt blocks startup, and Enter on it runs a global npm install.
        parts = ["codex", "--config", "check_for_update_on_startup=false"]
        if command.continue_session:
            parts.extend(("resume", "--last"))
        if command.model:
            parts.extend(("--model", shlex.quote(command.model)))
        if command.thinking_level:
            parts.extend(
                ("--config", shlex.quote(f"model_reasoning_effort={command.thinking_level}"))
            )
        if command.system_prompt_file:
            path = shlex.quote(command.system_prompt_file)
            parts.extend(("--config", f'developer_instructions="$(cat {path})"'))
        if command.permission_mode == "plan":
            parts.extend(("--sandbox", "read-only"))
        elif command.skip_permissions:
            parts.append("--dangerously-bypass-approvals-and-sandbox")
        else:
            parts.extend(("--ask-for-approval", "on-request"))
        return " ".join(parts)
