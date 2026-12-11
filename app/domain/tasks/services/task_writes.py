import datetime
import json

from app.actions.agent_status_action import utc_now
from app.domain.tasks.constants.task_status import canonical_status
from app.domain.tasks.data.task_actor import TaskActor
from app.domain.tasks.exceptions import StaleTaskWrite, TaskRuleRejected
from app.domain.tasks.models import Task, TaskEvent
from app.domain.tasks.repositories.task_repository import TaskRepository
from app.events.sidebar_events import SidebarScope, broadcast_sidebar_changed

MIN_SHA_LENGTH = 7
TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"
MAX_WRITE_ATTEMPTS = 5


def _next_updated_at(previous: str | None) -> str:
    now = utc_now()
    if not previous or now > previous[:19]:
        return now
    later = datetime.datetime.strptime(previous[:19], TIMESTAMP_FORMAT) + datetime.timedelta(
        seconds=1
    )
    return later.strftime(TIMESTAMP_FORMAT)


async def _stored_updated_at(task_id: int) -> str | None:
    stored = await TaskRepository().find(task_id)
    if stored is None:
        raise TaskRuleRejected(f"task #{task_id} not found")
    return str(stored.updated_at) if stored.updated_at else None


async def write_task(task: Task, changes: dict, expected_updated_at: str | None = None) -> None:
    for _ in range(MAX_WRITE_ATTEMPTS):
        previous = await _stored_updated_at(task.id)
        if expected_updated_at is not None and previous != expected_updated_at:
            raise StaleTaskWrite(
                f"task #{task.id} changed since {expected_updated_at} (now {previous}); "
                "re-read it with get_task and retry"
            )
        values = {**changes, "updated_at": _next_updated_at(previous)}
        stored = {
            key: json.dumps(value) if isinstance(value, (list, dict)) else value
            for key, value in values.items()
        }
        query = Task.where("id", task.id)
        query = query.where("updated_at", previous) if previous else query.where_null("updated_at")
        if await query.update(stored):
            for key, value in values.items():
                setattr(task, key, value)
            await broadcast_sidebar_changed(SidebarScope.TASKS, task.project_id)
            return
    raise StaleTaskWrite(f"task #{task.id} kept changing during the write; retry")


def same_sha(left: str | None, right: str | None) -> bool:
    if not left or not right:
        return False
    left, right = left.strip().lower(), right.strip().lower()
    if min(len(left), len(right)) < MIN_SHA_LENGTH:
        return left == right
    return left.startswith(right) or right.startswith(left)


async def record_task_event(
    task_id: int,
    actor_agent_id: int | None,
    from_status: str | None,
    to_status: str | None,
    fields_changed: dict | None = None,
) -> TaskEvent:
    return await TaskEvent.create(
        {
            "task_id": task_id,
            "actor_agent_id": actor_agent_id,
            "from_status": from_status,
            "to_status": to_status,
            "fields_changed": fields_changed or {},
            "created_at": utc_now(),
        }
    )


async def revoke_stale_approval(task: Task, head_sha: str, actor: TaskActor) -> bool:
    if canonical_status(task.status) != "approved" or same_sha(head_sha, task.approved_sha):
        return False
    from_status = task.status
    await write_task(task, {"status": "in_review", "approved_sha": None})
    await record_task_event(
        task.id,
        actor.agent_id,
        from_status,
        "in_review",
        {"head_sha": head_sha, "reason": "head moved after approval"},
    )
    return True
