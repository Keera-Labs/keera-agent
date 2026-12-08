from app.domain.agents.actions.engineering_manager_provision_action import (
    EngineeringManagerProvisionAction,
)
from app.domain.agents.data.engineering_manager_contracts import SessionStopper
from app.models.Agent import Agent


class EngineeringManagerRestartAction:
    def __init__(self, session_stopper: SessionStopper | None = None) -> None:
        self.session_stopper = session_stopper

    @staticmethod
    def prepare(session_stopper: SessionStopper | None = None) -> "EngineeringManagerRestartAction":
        return EngineeringManagerRestartAction(session_stopper=session_stopper)

    async def handle(self) -> Agent:
        agent = await EngineeringManagerProvisionAction.prepare().handle()
        if getattr(agent, "session_id", None):
            if self.session_stopper is not None:
                await self.session_stopper.stop(agent.session_id)
            await Agent.where("id", agent.id).update({"session_id": None, "status": "idle"})
            agent = await Agent.find_or_fail(agent.id)
        return agent
