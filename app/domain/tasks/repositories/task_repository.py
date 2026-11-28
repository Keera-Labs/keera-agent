from app.domain.tasks.constants.task_status import ACTIVE_STATUSES
from app.domain.tasks.filters.task_filters import (
    live,
    recent_completion_cutoff,
    recently_active,
    with_status,
)
from app.domain.tasks.models import Task


class TaskRepository:
    async def find(self, task_id: int) -> Task | None:
        return await Task.find(task_id)

    async def find_or_fail(self, task_id: int) -> Task:
        return await Task.find_or_fail(task_id)

    async def find_live(self, task_id: int) -> Task | None:
        return await live(Task.where("id", task_id)).first()

    async def with_ids(self, task_ids: list[int]):
        return await Task.where_in("id", task_ids).get()

    async def find_by_idempotency_key(self, project_id: int, idempotency_key: str) -> Task | None:
        return (
            await Task.where("project_id", project_id)
            .where("idempotency_key", idempotency_key)
            .first()
        )

    async def live_for_project(self, project_id: int):
        return await live(Task.where("project_id", project_id)).get()

    async def recently_active_for_project(self, project_id: int):
        query = live(Task.where("project_id", project_id))
        return await recently_active(query, recent_completion_cutoff()).paginate()

    async def listed_for_project(self, project_id: int, status: str | None = None):
        query = live(Task.where("project_id", project_id))
        cutoff = recent_completion_cutoff()
        if status:
            return await with_status(query, status, cutoff).get()
        return await recently_active(query, cutoff).get()

    async def active_for_project(self, project_id: int):
        return await (
            live(Task.where("project_id", project_id).where_in("status", list(ACTIVE_STATUSES)))
            .order_by("id", "asc")
            .get()
        )
