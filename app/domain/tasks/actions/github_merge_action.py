from dataclasses import dataclass

from app.actions.agent_message_send_action import AgentMessageSendAction
from app.domain.tasks.actions.task_merge_action import TaskMergeAction
from app.domain.tasks.constants.task_status import canonical_status
from app.domain.tasks.data.task_actor import TaskActor
from app.domain.tasks.exceptions import TaskRuleRejected
from app.domain.tasks.models import Task
from app.domain.tasks.repositories.task_pull_request_repository import TaskPullRequestRepository
from app.domain.tasks.services.task_writes import record_task_event, write_task
from app.models.Agent import Agent

ALREADY_MERGED = {"merged", "done", "cancelled"}


@dataclass(frozen=True)
class MergedPullRequest:
    number: int
    title: str
    url: str
    head_sha: str
    base_branch: str


@dataclass(frozen=True)
class GithubSender:
    name: str = "GitHub"
    id: int = 0


class GithubMergeAction:
    def __init__(self, pull_request: MergedPullRequest):
        self.pull_request = pull_request

    @staticmethod
    def prepare(pull_request: MergedPullRequest) -> "GithubMergeAction":
        return GithubMergeAction(pull_request)

    async def handle(self) -> list[int]:
        tasks = await TaskPullRequestRepository().for_pull_request(
            self.pull_request.number, self.pull_request.url
        )
        recorded = []
        for task in tasks:
            if canonical_status(task.status) in ALREADY_MERGED:
                continue
            await self._record_merge(task)
            await self._notify(task)
            recorded.append(task.id)
        return recorded

    async def _record_merge(self, task: Task) -> None:
        pm = await self._project_pm(task.project_id)
        try:
            await TaskMergeAction.prepare(
                task, TaskActor(agent=pm), self.pull_request.head_sha
            ).handle()
        except TaskRuleRejected:
            await self._record_authoritative_merge(task)

    async def _record_authoritative_merge(self, task: Task) -> None:
        from_status = task.status
        await write_task(
            task,
            {
                "status": "merged",
                "merged_sha": self.pull_request.head_sha,
                "completed_at": task.completed_at_for("merged"),
            },
        )
        await record_task_event(
            task.id,
            None,
            from_status,
            "merged",
            {"merged_sha": self.pull_request.head_sha, "reason": "merged on GitHub"},
        )

    async def _notify(self, task: Task) -> None:
        assignee = await self._assignee(task)
        message = self._message(task)
        notified = set()
        for recipient in [await self._orchestrator(task, assignee), assignee]:
            if recipient is None or recipient.id in notified:
                continue
            notified.add(recipient.id)
            await AgentMessageSendAction.prepare(GithubSender(), recipient, message).execute()

    def _message(self, task: Task) -> str:
        pull_request = self.pull_request
        return (
            f'PR #{pull_request.number} "{pull_request.title}" merged on GitHub into '
            f"{pull_request.base_branch} at {pull_request.head_sha} ({pull_request.url}); "
            f"task #{task.id} is now merged. If you have a next stacked PR, rebase it onto "
            f"{pull_request.base_branch} and open it now."
        )

    async def _assignee(self, task: Task) -> Agent | None:
        return await Agent.where_null("deleted_at").where("task_id", task.id).first()

    async def _project_pm(self, project_id: int) -> Agent | None:
        return (
            await Agent.where_null("deleted_at")
            .where("project_id", project_id)
            .where("agent_type", "pm")
            .order_by("id", "asc")
            .first()
        )

    async def _orchestrator(self, task: Task, assignee: Agent | None) -> Agent | None:
        orchestrator_id = getattr(assignee, "orchestrator_id", None)
        if orchestrator_id:
            orchestrator = await Agent.where_null("deleted_at").where("id", orchestrator_id).first()
            if orchestrator:
                return orchestrator
        return await self._project_pm(task.project_id)
