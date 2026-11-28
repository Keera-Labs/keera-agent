from app.domain.tasks.models import Task, TaskDependency
from app.domain.tasks.repositories.task_dependency_repository import TaskDependencyRepository
from app.domain.tasks.services.task_writes import record_task_event


class TaskDependencyStoreAction:
    def __init__(self, task: Task, upstream: Task, hard: bool, actor_agent_id: int | None) -> None:
        self.task: Task = task
        self.upstream: Task = upstream
        self.hard: bool = hard
        self.actor_agent_id: int | None = actor_agent_id
        self.dependencies: TaskDependencyRepository = TaskDependencyRepository()

    @staticmethod
    def prepare(
        task: Task, upstream: Task, hard: bool, actor_agent_id: int | None
    ) -> "TaskDependencyStoreAction":
        return TaskDependencyStoreAction(task, upstream, hard, actor_agent_id)

    async def handle(self) -> None:
        existing = await self.dependencies.find_edge(self.task.id, self.upstream.id)
        if existing:
            await existing.update({"hard": self.hard})
        else:
            await TaskDependency.create(
                {"task_id": self.task.id, "depends_on_task_id": self.upstream.id, "hard": self.hard}
            )
        await record_task_event(
            self.task.id,
            self.actor_agent_id,
            self.task.status,
            self.task.status,
            {"depends_on": self.upstream.id, "hard": self.hard},
        )
