from app.controllers.agent_controller import stop_agent_session
from app.domain.agents.actions.engineering_manager_provision_action import (
    EngineeringManagerProvisionAction,
)
from app.models.Agent import Agent


class EngineeringManagerRestartAction:
    @staticmethod
    def prepare() -> "EngineeringManagerRestartAction":
        return EngineeringManagerRestartAction()

    async def handle(self) -> Agent:
        agent = await EngineeringManagerProvisionAction.prepare().handle()
        if getattr(agent, "session_id", None):
            await stop_agent_session(agent.session_id)
            await Agent.where("id", agent.id).update({"session_id": None, "status": "idle"})
            agent = await Agent.find_or_fail(agent.id)
        return agent
