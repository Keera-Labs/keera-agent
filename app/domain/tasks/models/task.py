import datetime

from fastapi_startkit.masoniteorm import Model

from app.constant.complexity import TaskComplexity
from app.domain.tasks.constants.task_status import TERMINAL_STATUSES
from app.models.casts import NullableInt

REVIEW_FIELDS = (
    "pr_number",
    "pr_url",
    "branch",
    "additions",
    "deletions",
    "review_note",
    "progress_step",
    "progress_total",
)


class Task(Model):
    __table__ = "tasks"
    __timestamps__ = False

    id: int
    project_id: int
    title: str | None
    body: str | None
    assignees: list
    acceptance_criteria: list
    testing_methods: list
    validation_steps: list
    priority: str | None
    complexity: TaskComplexity
    status: str | None
    pr_number: NullableInt
    pr_url: str | None
    branch: str | None
    additions: NullableInt
    deletions: NullableInt
    review_note: str | None
    progress_step: NullableInt
    progress_total: NullableInt
    idempotency_key: str | None
    head_sha: str | None
    approved_sha: str | None
    merged_sha: str | None
    deleted_at: str | None
    completed_at: str | None
    created_at: str | None
    updated_at: str | None

    def completed_at_for(self, status: str) -> str | None:
        """completed_at after moving to `status`: stamped on entering a terminal
        status, kept while it stays terminal, cleared when reopened.

        Stamped in naive UTC, like created_at — the frontend parses completed_at
        as UTC, so a local-time stamp here shifts the "Completed today" grouping
        by the server's UTC offset.
        """
        if status not in TERMINAL_STATUSES:
            return None
        if self.status in TERMINAL_STATUSES and self.completed_at:
            return self.completed_at
        return datetime.datetime.now(datetime.UTC).replace(tzinfo=None).isoformat()
