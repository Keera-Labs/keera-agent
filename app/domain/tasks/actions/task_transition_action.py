from app.domain.tasks.constants.task_status import canonical_status
from app.domain.tasks.data.task_actor import TaskActor
from app.domain.tasks.models import Task
from app.domain.tasks.services.task_policy import (
    TaskRules,
    dependency_violations,
    ownership_violations,
    transition_violations,
)
from app.domain.tasks.services.task_writes import record_task_event, write_task

APPROVAL_SURVIVES = {"approved", "merged", "done"}


class TaskTransitionAction:
    def __init__(
        self,
        task: Task,
        status: str,
        actor: TaskActor,
        head_sha: str | None = None,
        fields: dict | None = None,
        merge_gate_passed: bool = False,
    ):
        self.task = task
        self.status = status
        self.actor = actor
        self.head_sha = head_sha
        self.fields = fields or {}
        self.merge_gate_passed = merge_gate_passed

    @staticmethod
    def prepare(task: Task, status: str, actor: TaskActor, **options) -> "TaskTransitionAction":
        return TaskTransitionAction(task, status, actor, **options)

    async def handle(self) -> list[str]:
        rules = await TaskRules.for_project(self.task.project_id)
        rules.require_identity(self.actor)
        transition = [
            *transition_violations(self.task.status, self.status),
            *self._gate_violations(),
            *await dependency_violations(self.task, self.status),
        ]
        ownership = ownership_violations(self.task, self.status, rules.effective_actor(self.actor))
        warnings = rules.settle(self.task.id, transition, ownership)

        from_status = self.task.status
        changes = self._changes()
        await write_task(self.task, changes)
        recorded = {key: changes[key] for key in changes if key != "status"}
        if warnings:
            recorded["warnings"] = warnings
        await record_task_event(
            self.task.id, self.actor.agent_id, from_status, self.status, recorded
        )
        return warnings

    def _gate_violations(self) -> list[str]:
        target = canonical_status(self.status)
        if target == "merged" and not self.merge_gate_passed:
            return ["merged is set only by record_merge"]
        if target == "approved" and not self.head_sha:
            return ["approved requires head_sha"]
        return []

    def _changes(self) -> dict:
        changes = {
            **self.fields,
            "status": self.status,
            "completed_at": self.task.completed_at_for(self.status),
        }
        target = canonical_status(self.status)
        if self.head_sha:
            changes["head_sha"] = self.head_sha
        if target == "approved":
            changes["approved_sha"] = self.head_sha
        elif target not in APPROVAL_SURVIVES:
            changes["approved_sha"] = None
        return changes
