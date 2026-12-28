import re

from fastapi_startkit_telescope import Telescope

IGNORED_PATTERNS = [
    r"^/build/",
    r"^/@vite",
    r"^/api/projects/[^/]+/(usage|messages|agents|default-agent)$",
    r"^/api/projects/[^/]+/git/(status|worktrees|branches)",
    r"^/api/agents/[^/]+/(output|checkin|questions|relay-messages|permissions)$",
]

SENSITIVE_PATTERNS = [
    r"^/mcp",
    r"^/settings",
    r"^/configurations",
    r"^/[^/]+/configurations",
    r"^/api/settings",
    r"^/api/global-settings",
    r"^/api/mcp-servers",
    r"^/api/projects/[^/]+/mcp-servers",
    r"^/api/plugins",
    r"^/api/github/webhook",
    r"^/api/agent-relay",
    r"^/api/agent-questions/[^/]+/answer",
    r"^/api/projects/[^/]+/(files|worktree-files|git/diff)",
]

SENSITIVE_TABLES = frozenset(
    {"mcp_servers", "global_settings", "plugins", "project_plugins", "terminal_outputs"}
)

_IGNORED = re.compile("|".join(IGNORED_PATTERNS))
_SENSITIVE = re.compile("|".join(SENSITIVE_PATTERNS))


def rejects_request(request) -> bool:
    return bool(_IGNORED.search(request.path) or _SENSITIVE.search(request.path))


def rejects_query(query) -> bool:
    return query.table in SENSITIVE_TABLES


def register_rejections() -> None:
    Telescope.reset_rejections()
    Telescope.reject_request(rejects_request)
    Telescope.reject_query(rejects_query)
