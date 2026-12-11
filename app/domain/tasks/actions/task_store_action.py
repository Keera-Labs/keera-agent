from app.domain.tasks.models import Task
from app.domain.tasks.services.task_writes import record_task_event
from app.events.sidebar_events import SidebarScope, broadcast_sidebar_changed

INITIAL_STATUS = "pending"


class TaskStoreAction:
    def __init__(self, project_id: int, attributes: dict, actor_agent_id: int | None) -> None:
        self.project_id: int = project_id
        self.attributes: dict = attributes
        self.actor_agent_id: int | None = actor_agent_id

    @staticmethod
    def prepare(
        project_id: int, attributes: dict, actor_agent_id: int | None = None
    ) -> "TaskStoreAction":
        return TaskStoreAction(project_id, attributes, actor_agent_id)

    async def handle(self) -> Task:
        task = await Task.create(
            {**self.attributes, "project_id": self.project_id, "status": INITIAL_STATUS}
        )
        await record_task_event(
            task.id, self.actor_agent_id, None, INITIAL_STATUS, self._recorded_fields(task)
        )
        await broadcast_sidebar_changed(SidebarScope.TASKS, self.project_id)
        return task

    def _recorded_fields(self, task: Task) -> dict:
        fields = {"title": task.title}
        if "idempotency_key" in self.attributes:
            fields["idempotency_key"] = self.attributes["idempotency_key"]
        return fields
