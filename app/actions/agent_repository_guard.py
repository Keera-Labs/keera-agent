from app.constant.agent_types import AgentType
from app.infrastructure.services.vcs.git.repository_state import ensure_worktree_base
from app.models.Project import Project


async def ensure_agent_repository_ready(project: Project, agent_type: str) -> None:
    if agent_type != AgentType.PM.value:
        await ensure_worktree_base(project.path)
