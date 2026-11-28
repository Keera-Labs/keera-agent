from app.domain.tasks.models import Task
from app.domain.tasks.repositories.task_repository import TaskRepository
from app.domain.tasks.services.task_writes import record_task_event, write_task


class TaskUpdateAction:
    def __init__(self, task_id: int, changes: dict) -> None:
        self.task_id: int = task_id
        self.changes: dict = changes
        self.tasks: TaskRepository = TaskRepository()

    @staticmethod
    def prepare(task_id: int, changes: dict) -> "TaskUpdateAction":
        return TaskUpdateAction(task_id, changes)

    async def handle(self) -> Task:
        task = await self.tasks.find_or_fail(self.task_id)
        changes = dict(self.changes)
        from_status = task.status
        if "status" in changes:
            changes["completed_at"] = task.completed_at_for(changes["status"])

        await write_task(task, changes)
        await record_task_event(task.id, None, from_status, task.status, changes)
        return task
