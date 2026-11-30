from app.domain.tasks.models import Task


class TaskPullRequestRepository:
    async def for_pull_request(self, number: int, html_url: str) -> list[Task]:
        candidates = await Task.where("pr_number", number).where_null("deleted_at").get()
        return [task for task in candidates if _same_url(task.pr_url, html_url)]


def _same_url(left: str | None, right: str) -> bool:
    return bool(left) and left.rstrip("/").lower() == right.rstrip("/").lower()
