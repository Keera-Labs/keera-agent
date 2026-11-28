from app.actions.agent_status_action import utc_now
from app.domain.tasks.constants.task_status import TERMINAL_STATUSES
from app.domain.tasks.models import Task
from app.domain.tasks.repositories.task_repository import TaskRepository
from app.domain.tasks.services.task_writes import record_task_event, write_task


class TaskDeleteAction:
    def __init__(self, task_id: int, actor_agent_id: int | None, warnings: list[str]) -> None:
        self.task_id: int = task_id
        self.actor_agent_id: int | None = actor_agent_id
        self.warnings: list[str] = warnings
        self.tasks: TaskRepository = TaskRepository()

    @staticmethod
    def prepare(
        task_id: int, actor_agent_id: int | None = None, warnings: list[str] | None = None
    ) -> "TaskDeleteAction":
        return TaskDeleteAction(task_id, actor_agent_id, warnings or [])

    async def handle(self) -> Task:
        task = await self.tasks.find_or_fail(self.task_id)
        from_status = task.status
        status = from_status if from_status in TERMINAL_STATUSES else "cancelled"
        now = utc_now()
        await write_task(
            task,
            {"status": status, "completed_at": task.completed_at_for(status), "deleted_at": now},
        )
        fields = {"deleted_at": now, **({"warnings": self.warnings} if self.warnings else {})}
        await record_task_event(task.id, self.actor_agent_id, from_status, status, fields)
        return task
