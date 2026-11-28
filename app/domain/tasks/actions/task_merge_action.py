from app.domain.tasks.actions.task_transition_action import TaskTransitionAction
from app.domain.tasks.constants.task_status import canonical_status
from app.domain.tasks.data.task_actor import TaskActor
from app.domain.tasks.exceptions import TaskRuleRejected
from app.domain.tasks.models import Task
from app.domain.tasks.services.task_policy import TaskRules, pm_only_violations
from app.domain.tasks.services.task_writes import revoke_stale_approval, same_sha


class TaskMergeAction:
    def __init__(self, task: Task, actor: TaskActor, merged_sha: str):
        self.task = task
        self.actor = actor
        self.merged_sha = merged_sha

    @staticmethod
    def prepare(task: Task, actor: TaskActor, merged_sha: str) -> "TaskMergeAction":
        return TaskMergeAction(task, actor, merged_sha)

    async def handle(self) -> list[str]:
        rules = await TaskRules.for_project(self.task.project_id)
        rules.require_identity(self.actor)
        warnings = rules.settle(
            self.task.id,
            [],
            pm_only_violations("record a merge", rules.effective_actor(self.actor)),
        )
        if canonical_status(self.task.status) != "approved" or not self.task.approved_sha:
            raise TaskRuleRejected(
                f"task #{self.task.id} is not approved (status {self.task.status})"
            )
        if not same_sha(self.merged_sha, self.task.approved_sha):
            await revoke_stale_approval(self.task, self.merged_sha, self.actor)
            raise TaskRuleRejected(
                f"merged head {self.merged_sha} does not match approved_sha "
                f"{self.task.approved_sha}; task #{self.task.id} is back in in_review"
            )
        return (
            warnings
            + await TaskTransitionAction(
                self.task,
                "merged",
                self.actor,
                fields={"merged_sha": self.merged_sha},
                merge_gate_passed=True,
            ).handle()
        )
