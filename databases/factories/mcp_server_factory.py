from fastapi_startkit.masoniteorm import Factory

from app.domain.settings.models import McpServer


class McpServerFactory(Factory):
    model = McpServer

    def definition(self) -> dict:
        slug = self.fake.unique.slug()
        return {
            "project_id": None,
            "name": f"mcp-{slug}",
            "transport": "stdio",
            "command": "npx",
            "args": ["-y", f"@modelcontextprotocol/server-{slug}"],
            "url": None,
            "env": {},
            "enabled": True,
            "providers": ["claude", "codex", "gemini"],
            "source": "user",
        }
