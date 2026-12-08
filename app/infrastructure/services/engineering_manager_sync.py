from app.actions.claude_hook_action import ClaudeHookAction
from app.actions.mcp_setting_write_action import sync_global_mcp_config


class EngineeringManagerDirectorySyncer:
    def sync(self, directory: str) -> None:
        sync_global_mcp_config(directory)
        ClaudeHookAction.prepare(directory).execute()
