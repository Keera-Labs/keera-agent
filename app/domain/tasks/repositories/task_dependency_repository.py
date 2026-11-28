from app.domain.tasks.models import TaskDependency


class TaskDependencyRepository:
    async def for_task(self, task_id: int):
        return await TaskDependency.where("task_id", task_id).get()

    async def for_tasks(self, task_ids: list[int]):
        return await TaskDependency.where_in("task_id", task_ids).get()

    async def find_edge(self, task_id: int, depends_on_task_id: int) -> TaskDependency | None:
        return (
            await TaskDependency.where("task_id", task_id)
            .where("depends_on_task_id", depends_on_task_id)
            .first()
        )

    async def depends_on(self, task_id: int, target_id: int) -> bool:
        seen = set()
        frontier = [task_id]
        while frontier:
            current = frontier.pop()
            if current == target_id:
                return True
            if current in seen:
                continue
            seen.add(current)
            frontier.extend(d.depends_on_task_id for d in await self.for_task(current))
        return False
