from app.domain.tasks.models import TaskEvent


class TaskEventRepository:
    async def history(self, task_id: int):
        return await TaskEvent.where("task_id", task_id).order_by("id", "asc").get()
