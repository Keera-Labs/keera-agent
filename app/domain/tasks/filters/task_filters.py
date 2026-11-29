import datetime

from app.domain.tasks.constants.task_status import TERMINAL_STATUSES, TaskStatus, canonical_status

RECENTLY_COMPLETED_DAYS = 7


def recent_completion_cutoff() -> str:
    now = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
    return (now - datetime.timedelta(days=RECENTLY_COMPLETED_DAYS)).isoformat()


def live(query):
    return query.where_null("deleted_at")


def recently_active(query, cutoff: str):
    return query.where(
        lambda q: q.where_not_in("tasks.status", list(TERMINAL_STATUSES)).or_where(
            "tasks.completed_at", ">=", cutoff
        )
    )


def matching_statuses(status: str) -> list[str]:
    return [s.value for s in TaskStatus if canonical_status(s.value) == canonical_status(status)]


def with_status(query, status: str, cutoff: str):
    query = query.where_in("status", matching_statuses(status))
    if canonical_status(status) == "done":
        query = query.where("completed_at", ">=", cutoff)
    return query
