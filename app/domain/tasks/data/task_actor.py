from dataclasses import dataclass

from app.domain.tasks.models import Task
from app.models.Agent import Agent


@dataclass(frozen=True)
class TaskActor:
    agent: Agent | None = None
    authenticated: bool = False

    @property
    def agent_id(self) -> int | None:
        return self.agent.id if self.agent else None

    def is_type(self, agent_type: str) -> bool:
        return self.agent is not None and self.agent.agent_type == agent_type

    def is_assignee(self, task: Task) -> bool:
        return self.agent is not None and self.agent.task_id == task.id
