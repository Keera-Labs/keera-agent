import json
from typing import Optional

from fastapi_startkit.mcp import Response, Tool
from pydantic import BaseModel, Field

from app.application.api.tasks.requests.task_request import TaskReviewFields
from app.domain.projects.repositories.project_repository import ProjectRepository
from app.domain.tasks.actions.task_delete_action import TaskDeleteAction
from app.domain.tasks.actions.task_dependency_store_action import TaskDependencyStoreAction
from app.domain.tasks.actions.task_merge_action import TaskMergeAction
from app.domain.tasks.actions.task_store_action import TaskStoreAction
from app.domain.tasks.actions.task_transition_action import TaskTransitionAction
from app.domain.tasks.constants.task_status import TaskStatus
from app.domain.tasks.exceptions import TaskRuleRejected
from app.domain.tasks.models import REVIEW_FIELDS, Task
from app.domain.tasks.repositories.task_dependency_repository import TaskDependencyRepository
from app.domain.tasks.repositories.task_event_repository import TaskEventRepository
from app.domain.tasks.repositories.task_repository import TaskRepository
from app.domain.tasks.services.task_policy import (
    TaskRules,
    blockers_by_task,
    blocking_dependencies,
    pm_only_violations,
    task_actor,
)
from app.domain.tasks.services.task_writes import (
    record_task_event,
    revoke_stale_approval,
    write_task,
)
from app.infrastructure.services.vcs.git.pull_request_head import merged_pull_request_head

ACTOR_FIELD_DESCRIPTION = (
    "Your own agent ID. Optional: recorded in the task history when your MCP client "
    "sends no agent token."
)
RELAY_SHA_FIELDS = ("head_sha", "approved_sha", "merged_sha")


def _load_json(value) -> list:
    if not value:
        return []
    if isinstance(value, list):
        return value
    try:
        return json.loads(value)
    except (ValueError, TypeError):
        return []


def _serialize_task(t: Task) -> dict:
    return {
        "id": t.id,
        "title": t.title,
        "body": t.body,
        "priority": t.priority or "medium",
        "status": t.status,
        "assignees": _load_json(t.assignees),
        "acceptance_criteria": _load_json(t.acceptance_criteria),
        "testing_methods": _load_json(t.testing_methods),
        "validation_steps": _load_json(t.validation_steps),
        **{field: getattr(t, field, None) for field in REVIEW_FIELDS},
        **{field: getattr(t, field, None) for field in RELAY_SHA_FIELDS},
        "completed_at": t.completed_at,
        "deleted_at": t.deleted_at,
        "created_at": str(t.created_at),
        "updated_at": str(t.updated_at),
    }


def _with_warnings(text: str, warnings: list[str]) -> str:
    return "\n".join([text, *(f"Warning: {w} (advisory)" for w in warnings)])


class CreateTaskInput(BaseModel):
    project_path: str = Field(
        description="Absolute path of the project (use the current working directory)."
    )
    title: str = Field(description="Short, imperative title. e.g. 'Add CSV export for tasks'.")
    body: Optional[str] = Field(
        default=None, description="One-paragraph summary of what needs to be built and why."
    )
    acceptance_criteria: list[str] = Field(
        min_length=1,
        description="Concrete, checkable statements that define when the task is done.",
    )
    testing_methods: list[str] = Field(
        min_length=1, description="How the feature will be tested (unit, integration, manual, e2e)."
    )
    validation_steps: list[str] = Field(
        min_length=1, description="QA / edge-case checks to perform before marking done."
    )
    priority: str = Field(
        default="medium",
        pattern="^(low|medium|high)$",
        description="Task priority. Default: medium.",
    )
    assignees: list[str] = Field(
        default_factory=list, description="Names of people assigned to this task (can be empty)."
    )
    idempotency_key: Optional[str] = Field(
        default=None,
        description="Optional key; repeating a create with the same key returns the existing task.",
    )
    actor_agent_id: Optional[int] = Field(default=None, description=ACTOR_FIELD_DESCRIPTION)


class CreateTaskTool(Tool):
    name = "create_task"
    description = (
        "Create a well-planned task in the current Keera project. "
        "Before calling this tool, think through the full implementation plan: "
        "what 'done' looks like (acceptance_criteria), how it will be tested "
        "(testing_methods), and what edge cases / QA steps are needed "
        "(validation_steps). All three are required."
    )

    def schema(self):
        return CreateTaskInput

    async def handle(self, arguments: dict) -> Response:
        project = await ProjectRepository().find_by_path(arguments["project_path"])
        if not project:
            return Response.text(
                f"Error: no Keera project found at path '{arguments['project_path']}'"
            )

        title = arguments["title"].strip()
        if not title:
            return Response.text("Error: title is required")

        actor = await task_actor(arguments.get("actor_agent_id"))
        try:
            (await TaskRules.for_project(project.id)).require_identity(actor)
        except TaskRuleRejected as exc:
            return Response.text(f"Error: {exc}")

        idempotency_key = (arguments.get("idempotency_key") or "").strip() or None
        if idempotency_key:
            existing = await TaskRepository().find_by_idempotency_key(project.id, idempotency_key)
            if existing:
                return Response.text(
                    f"✓ Task #{existing.id} created: {existing.title} (existing task for this idempotency_key)"
                )

        task = await TaskStoreAction.prepare(
            project.id,
            {
                "title": title,
                "body": (arguments.get("body") or "").strip() or None,
                "priority": arguments.get("priority", "medium"),
                "assignees": json.dumps(arguments.get("assignees") or []),
                "acceptance_criteria": json.dumps(arguments.get("acceptance_criteria") or []),
                "testing_methods": json.dumps(arguments.get("testing_methods") or []),
                "validation_steps": json.dumps(arguments.get("validation_steps") or []),
                "idempotency_key": idempotency_key,
            },
            actor.agent_id,
        ).handle()

        ac = arguments.get("acceptance_criteria") or []
        lines = [f"✓ Task #{task.id} created: {title}", ""]
        if ac:
            lines.append("Acceptance criteria:")
            for c in ac:
                lines.append(f"  • {c}")
        return Response.text("\n".join(lines))


class ListTasksInput(BaseModel):
    project_path: str = Field(
        description="Absolute path of the project (use the current working directory)."
    )
    status: Optional[str] = Field(
        default=None,
        pattern=TaskStatus.pattern(),
        description="Filter by status. Omit to return all tasks.",
    )


class ListTasksTool(Tool):
    name = "list_tasks"
    description = "List tasks for the current Keera project, optionally filtered by status."

    def schema(self):
        return ListTasksInput

    async def handle(self, arguments: dict) -> Response:
        project = await ProjectRepository().find_by_path(arguments["project_path"])
        if not project:
            return Response.text(
                f"Error: no Keera project found at path '{arguments['project_path']}'"
            )

        tasks = await TaskRepository().listed_for_project(project.id, arguments.get("status"))

        if not tasks:
            return Response.text("No tasks found.")

        blockers_of = await blockers_by_task([t.id for t in tasks])
        lines = []
        for t in tasks:
            priority = t.priority or "medium"
            line = f"[{t.status}] #{t.id} {t.title or t.body}  ({priority})"
            blockers = blockers_of.get(t.id)
            if blockers:
                line += "  blocked by " + ", ".join(f"#{b}" for b in blockers)
            lines.append(line)
        return Response.text("\n".join(lines))


class GetTaskInput(BaseModel):
    task_id: int = Field(description="The numeric task ID.")


class GetTaskTool(Tool):
    name = "get_task"
    description = "Get full details of a single task by ID."

    def schema(self):
        return GetTaskInput

    async def handle(self, arguments: dict) -> Response:
        task = await TaskRepository().find(arguments["task_id"])
        if not task:
            return Response.text(f"Error: task #{arguments['task_id']} not found")

        t = _serialize_task(task)
        lines = [
            f"#{t['id']} {t['title']}",
            f"Status:   {t['status']}",
            f"Priority: {t['priority']}",
            f"Assignees: {', '.join(t['assignees']) if t['assignees'] else 'none'}",
            f"Created:  {t['created_at']}",
            f"Updated:  {t['updated_at']}",
            *([f"Completed: {t['completed_at']}"] if t["completed_at"] else []),
            *([f"Deleted:  {t['deleted_at']}"] if t["deleted_at"] else []),
            *(
                f"{field}: {t[field]}"
                for field in (*REVIEW_FIELDS, *RELAY_SHA_FIELDS)
                if t[field] is not None
            ),
            *(await _dependency_lines(task.id)),
            "",
            "Body:",
            t["body"] or "(none)",
        ]
        if t["acceptance_criteria"]:
            lines += ["", "Acceptance criteria:"] + [f"  • {c}" for c in t["acceptance_criteria"]]
        if t["testing_methods"]:
            lines += ["", "Testing methods:"] + [f"  • {m}" for m in t["testing_methods"]]
        if t["validation_steps"]:
            lines += ["", "Validation steps:"] + [f"  • {s}" for s in t["validation_steps"]]
        return Response.text("\n".join(lines))


async def _dependency_lines(task_id: int) -> list[str]:
    dependencies = await TaskDependencyRepository().for_task(task_id)
    if not dependencies:
        return []
    blockers = await blocking_dependencies(task_id)
    depends_on = ", ".join(
        f"#{d.depends_on_task_id}{' (hard)' if d.hard else ''}" for d in dependencies
    )
    lines = [f"Depends on: {depends_on}"]
    if blockers:
        lines.append("Blocked by: " + ", ".join(f"#{b}" for b in blockers))
    return lines


class UpdateTaskInput(TaskReviewFields):
    task_id: int = Field(description="The numeric task ID.")
    title: Optional[str] = None
    body: Optional[str] = None
    priority: Optional[str] = Field(default=None, pattern="^(low|medium|high)$")
    assignees: Optional[list[str]] = None
    acceptance_criteria: Optional[list[str]] = None
    testing_methods: Optional[list[str]] = None
    validation_steps: Optional[list[str]] = None
    head_sha: Optional[str] = Field(
        default=None,
        description="Current head commit of the task's PR. A new head after approval sends the task back to in_review.",
    )
    expected_updated_at: Optional[str] = Field(
        default=None,
        description="The task's Updated value from get_task; the update is refused if the task changed since.",
    )
    actor_agent_id: Optional[int] = Field(default=None, description=ACTOR_FIELD_DESCRIPTION)


class UpdateTaskTool(Tool):
    name = "update_task"
    description = (
        "Update any fields of a task (title, body, acceptance_criteria, testing_methods, "
        "validation_steps, priority, assignees). Also report your work on it: pr_number, "
        "pr_url, branch, head_sha, additions/deletions (diff line counts), review_note, and "
        "progress_step/progress_total (e.g. step 2 of 5). Pass expected_updated_at to "
        "refuse a stale write."
    )

    def schema(self):
        return UpdateTaskInput

    async def handle(self, arguments: dict) -> Response:
        task = await TaskRepository().find_live(arguments["task_id"])
        if not task:
            return Response.text(f"Error: task #{arguments['task_id']} not found")

        changes = {}
        for field in ["title", "body", "priority", "head_sha", *REVIEW_FIELDS]:
            if arguments.get(field) is not None:
                changes[field] = arguments[field]
        for field in ["assignees", "acceptance_criteria", "testing_methods", "validation_steps"]:
            if arguments.get(field) is not None:
                changes[field] = json.dumps(arguments[field])

        actor = await task_actor(arguments.get("actor_agent_id"))
        revoked = False
        try:
            (await TaskRules.for_project(task.project_id)).require_identity(actor)
            if changes:
                await write_task(task, changes, arguments.get("expected_updated_at"))
                await record_task_event(task.id, actor.agent_id, task.status, task.status, changes)
            if "head_sha" in changes:
                revoked = await revoke_stale_approval(task, changes["head_sha"], actor)
        except TaskRuleRejected as exc:
            return Response.text(f"Error: {exc}")

        text = f"Task #{task.id} '{task.title or task.body}' updated."
        if revoked:
            text += " Its head moved after approval, so it is back in in_review."
        return Response.text(text)


class UpdateTaskStatusInput(BaseModel):
    task_id: int = Field(description="The numeric task ID.")
    status: str = Field(pattern=TaskStatus.pattern())
    head_sha: Optional[str] = Field(
        default=None, description="The PR head commit being approved. Required for approved."
    )
    actor_agent_id: Optional[int] = Field(default=None, description=ACTOR_FIELD_DESCRIPTION)


class UpdateTaskStatusTool(Tool):
    name = "update_task_status"
    description = (
        "Change the status of a task. Lifecycle: created → assigned → acked → in_progress → "
        "in_review → approved (needs head_sha) → merged (via record_merge) → done; in_progress ↔ "
        "blocked; in_review → changes_requested → in_progress; any non-terminal → cancelled. "
        "The legacy names pending (= created) and completed (= done) are still accepted."
    )

    def schema(self):
        return UpdateTaskStatusInput

    async def handle(self, arguments: dict) -> Response:
        task = await TaskRepository().find_live(arguments["task_id"])
        if not task:
            return Response.text(f"Error: task #{arguments['task_id']} not found")
        status = arguments["status"]
        actor = await task_actor(arguments.get("actor_agent_id"))
        try:
            warnings = await TaskTransitionAction.prepare(
                task, status, actor, head_sha=arguments.get("head_sha")
            ).handle()
        except TaskRuleRejected as exc:
            return Response.text(f"Error: {exc}")
        return Response.text(
            _with_warnings(f"Task #{task.id} '{task.title or task.body}' → {task.status}", warnings)
        )


class DeleteTaskInput(BaseModel):
    task_id: int = Field(description="The numeric task ID to delete.")
    actor_agent_id: Optional[int] = Field(default=None, description=ACTOR_FIELD_DESCRIPTION)


class DeleteTaskTool(Tool):
    name = "delete_task"
    description = "Delete a task by ID. The task is cancelled and hidden; its history is kept."

    def schema(self):
        return DeleteTaskInput

    async def handle(self, arguments: dict) -> Response:
        task = await TaskRepository().find_live(arguments["task_id"])
        if not task:
            return Response.text(f"Error: task #{arguments['task_id']} not found")
        actor = await task_actor(arguments.get("actor_agent_id"))
        rules = await TaskRules.for_project(task.project_id)
        try:
            rules.require_identity(actor)
            warnings = rules.settle(
                task.id, [], pm_only_violations("delete a task", rules.effective_actor(actor))
            )
        except TaskRuleRejected as exc:
            return Response.text(f"Error: {exc}")

        title = task.title or task.body or f"#{task.id}"
        await TaskDeleteAction.prepare(task.id, actor.agent_id, warnings).handle()
        return Response.text(_with_warnings(f"Task '{title}' deleted.", warnings))


class GetTaskHistoryInput(BaseModel):
    task_id: int = Field(description="The numeric task ID.")


class GetTaskHistoryTool(Tool):
    name = "get_task_history"
    description = "Show the audit log of a task: every create, field change, status change and delete, with its actor."

    def schema(self):
        return GetTaskHistoryInput

    async def handle(self, arguments: dict) -> Response:
        events = await TaskEventRepository().history(arguments["task_id"])
        if not events:
            return Response.text(f"No history for task #{arguments['task_id']}.")
        lines = [f"History of task #{arguments['task_id']}:"]
        for event in events:
            actor = f"agent #{event.actor_agent_id}" if event.actor_agent_id else "unknown actor"
            transition = f"{event.from_status or '-'} → {event.to_status or '-'}"
            fields = json.dumps(event.fields_changed) if event.fields_changed else ""
            lines.append(f"  {event.created_at}  {actor}  {transition}  {fields}".rstrip())
        return Response.text("\n".join(lines))


class RecordMergeInput(BaseModel):
    task_id: int = Field(description="The numeric task ID.")
    merged_sha: Optional[str] = Field(
        default=None,
        description=(
            "The merged PR's head commit (gh pr view --json headRefOid), not the merge or squash "
            "commit. Omit to read it from GitHub through the task's pr_number or pr_url."
        ),
    )
    actor_agent_id: Optional[int] = Field(default=None, description=ACTOR_FIELD_DESCRIPTION)


class RecordMergeTool(Tool):
    name = "record_merge"
    description = (
        "Record that an approved task's PR was merged. The task moves to merged only when the "
        "merged head equals the approved head_sha; otherwise it goes back to in_review."
    )

    def schema(self):
        return RecordMergeInput

    async def handle(self, arguments: dict) -> Response:
        task = await TaskRepository().find_live(arguments["task_id"])
        if not task:
            return Response.text(f"Error: task #{arguments['task_id']} not found")
        actor = await task_actor(arguments.get("actor_agent_id"))
        merged_sha = arguments.get("merged_sha")
        try:
            if not merged_sha:
                merged_sha = await merged_pull_request_head(task)
            warnings = await TaskMergeAction.prepare(task, actor, merged_sha).handle()
        except TaskRuleRejected as exc:
            return Response.text(f"Error: {exc}")
        return Response.text(
            _with_warnings(f"Task #{task.id} merged at {merged_sha} → {task.status}", warnings)
        )


class AddTaskDependencyInput(BaseModel):
    task_id: int = Field(description="The task that waits.")
    depends_on_task_id: int = Field(description="The task it waits for.")
    hard: bool = Field(
        default=False,
        description="False: unblocked once the dependency reaches in_review. True: only once it is done.",
    )
    actor_agent_id: Optional[int] = Field(default=None, description=ACTOR_FIELD_DESCRIPTION)


class AddTaskDependencyTool(Tool):
    name = "add_task_dependency"
    description = (
        "Make a task wait for another one (e.g. QA waits for the implementation). A blocked task "
        "can't move forward until its dependency reaches in_review, or done for a hard dependency."
    )

    def schema(self):
        return AddTaskDependencyInput

    async def handle(self, arguments: dict) -> Response:
        task = await TaskRepository().find_live(arguments["task_id"])
        upstream = await TaskRepository().find_live(arguments["depends_on_task_id"])
        if not task or not upstream:
            missing = arguments["task_id"] if not task else arguments["depends_on_task_id"]
            return Response.text(f"Error: task #{missing} not found")
        if task.id == upstream.id:
            return Response.text("Error: a task cannot depend on itself")
        if task.project_id != upstream.project_id:
            return Response.text("Error: both tasks must belong to the same project")
        if await TaskDependencyRepository().depends_on(upstream.id, task.id):
            return Response.text(
                f"Error: task #{upstream.id} already depends on #{task.id}; this would form a cycle"
            )

        actor = await task_actor(arguments.get("actor_agent_id"))
        try:
            (await TaskRules.for_project(task.project_id)).require_identity(actor)
        except TaskRuleRejected as exc:
            return Response.text(f"Error: {exc}")

        hard = bool(arguments.get("hard"))
        await TaskDependencyStoreAction.prepare(task, upstream, hard, actor.agent_id).handle()
        return Response.text(
            f"Task #{task.id} now depends on #{upstream.id}{' (hard)' if hard else ''}."
        )


TASK_TOOLS = [
    CreateTaskTool,
    ListTasksTool,
    GetTaskTool,
    UpdateTaskTool,
    UpdateTaskStatusTool,
    DeleteTaskTool,
    GetTaskHistoryTool,
    RecordMergeTool,
    AddTaskDependencyTool,
]
