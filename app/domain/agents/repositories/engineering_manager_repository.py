from app.domain.agents.constants.engineering_manager import ENGINEERING_MANAGER_AGENT_TYPE
from app.models.Agent import Agent


class EngineeringManagerRepository:
    async def find(self) -> Agent | None:
        return (
            await Agent.where_null("project_id")
            .where("agent_type", ENGINEERING_MANAGER_AGENT_TYPE)
            .where_null("deleted_at")
            .order_by("id", "asc")
            .first()
        )
