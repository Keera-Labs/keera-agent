from typing import Any

from app.actions.agent_status_action import utc_now
from app.models.Agent import Agent
from app.models.AgentUsageReport import AgentUsageReport


class AgentUsageReportStoreAction:
    def __init__(self, agent_id: int, values: dict[str, Any]) -> None:
        self.agent_id: int = agent_id
        self.values: dict[str, Any] = values

    @staticmethod
    def prepare(agent_id: int, values: dict[str, Any]) -> "AgentUsageReportStoreAction":
        return AgentUsageReportStoreAction(agent_id, values)

    async def handle(self) -> AgentUsageReport:
        await Agent.find_or_fail(self.agent_id)
        await AgentUsageReport.upsert(
            {**self.values, "agent_id": self.agent_id, "updated_at": utc_now()}, "agent_id"
        )
        return await AgentUsageReport.where("agent_id", self.agent_id).first_or_fail()
