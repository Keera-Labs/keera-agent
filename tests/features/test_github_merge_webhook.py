import json
import uuid
from unittest.mock import AsyncMock, patch

from fastapi_startkit import Config

from app.actions.agent_message_send_action import AgentMessageSendAction
from app.domain.tasks.models import Task, TaskEvent
from app.infrastructure.services.code_host.github_webhook import sign_payload
from app.models.Agent import Agent
from databases.factories.agent_factory import AgentFactory
from databases.factories.project_factory import ProjectFactory
from databases.factories.task_factory import TaskFactory
from tests.test_case import TestCase

URL = "/api/github/webhook"
SECRET = "webhook-test-secret"
REPO = "Keera-Labs/keera-agent"
HEAD_SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
SEND = "app.actions.agent_message_send_action.AgentMessageSendAction.execute"
PREPARE = "app.domain.tasks.actions.github_merge_action.AgentMessageSendAction.prepare"


def merged_payload(number: int, head_sha: str = HEAD_SHA, merged: bool = True, action="closed"):
    return {
        "action": action,
        "repository": {"full_name": REPO},
        "pull_request": {
            "number": number,
            "title": "Add the thing",
            "html_url": f"https://github.com/{REPO}/pull/{number}",
            "merged": merged,
            "base": {"ref": "dev"},
            "head": {"sha": head_sha},
        },
    }


class TestGithubMergeWebhook(TestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.original_secret = Config.get("fastapi.github_webhook_secret")
        Config.set("fastapi.github_webhook_secret", SECRET)
        self.number = uuid.uuid4().int % 900000 + 1000
        self.project = await ProjectFactory.new().create()

    async def asyncTearDown(self):
        Config.set("fastapi.github_webhook_secret", self.original_secret)
        await super().asyncTearDown()

    async def _deliver(self, payload: dict, delivery: str | None = None):
        body = json.dumps(payload).encode()
        return await self.post(
            URL,
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-GitHub-Event": "pull_request",
                "X-GitHub-Delivery": delivery or uuid.uuid4().hex,
                "X-Hub-Signature-256": sign_payload(SECRET, body),
            },
        )

    async def _task(self, status: str, approved_sha: str | None = None, number=None) -> Task:
        number = number or self.number
        return await TaskFactory.new().create(
            project_id=self.project.id,
            status=status,
            approved_sha=approved_sha,
            pr_number=number,
            pr_url=f"https://github.com/{REPO}/pull/{number}",
        )

    async def _agent(self, **values) -> Agent:
        return await AgentFactory.new().create(project_id=self.project.id, **values)

    async def test_approved_task_with_matching_head_is_merged_through_merge_action(self):
        task = await self._task("approved", approved_sha=HEAD_SHA)
        with patch(SEND, new=AsyncMock(return_value=(1, True))):
            response = await self._deliver(merged_payload(self.number))
        response.assert_ok()
        self.assertEqual([task.id], response.json()["data"]["tasks"])
        stored = await Task.find(task.id)
        self.assertEqual("merged", stored.status)
        self.assertEqual(HEAD_SHA, stored.merged_sha)

    async def test_in_review_task_is_merged_because_github_is_authoritative(self):
        task = await self._task("in_review")
        with patch(SEND, new=AsyncMock(return_value=(1, True))):
            (await self._deliver(merged_payload(self.number))).assert_ok()
        stored = await Task.find(task.id)
        self.assertEqual("merged", stored.status)
        self.assertEqual(HEAD_SHA, stored.merged_sha)
        event = await TaskEvent.where("task_id", task.id).where("to_status", "merged").first()
        self.assertEqual("merged on GitHub", event.fields_changed["reason"])

    async def test_head_differing_from_approved_sha_still_records_the_merge(self):
        task = await self._task("approved", approved_sha="f" * 40)
        with patch(SEND, new=AsyncMock(return_value=(1, True))):
            (await self._deliver(merged_payload(self.number))).assert_ok()
        stored = await Task.find(task.id)
        self.assertEqual("merged", stored.status)
        self.assertEqual(HEAD_SHA, stored.merged_sha)

    async def _recipients_of_merge_messages(self) -> list[int]:
        recipients = []
        original = AgentMessageSendAction.prepare

        def capture(sender, recipient, content):
            recipients.append(recipient.id)
            return original(sender, recipient, content)

        with (
            patch(PREPARE, side_effect=capture),
            patch(SEND, new=AsyncMock(return_value=(1, True))),
        ):
            (await self._deliver(merged_payload(self.number))).assert_ok()
        return recipients

    async def test_assignee_and_its_orchestrator_are_both_messaged(self):
        pm = await self._agent(agent_type="pm")
        engineer = await self._agent(orchestrator_id=pm.id)
        task = await self._task("in_review")
        await Agent.where("id", engineer.id).update({"task_id": task.id})
        self.assertCountEqual([pm.id, engineer.id], await self._recipients_of_merge_messages())

    async def test_message_names_number_title_sha_and_base(self):
        await self._agent(agent_type="pm")
        await self._task("in_review")
        contents = []
        original = AgentMessageSendAction.prepare

        def capture(sender, recipient, content):
            contents.append(content)
            return original(sender, recipient, content)

        with (
            patch(PREPARE, side_effect=capture),
            patch(SEND, new=AsyncMock(return_value=(1, True))),
        ):
            (await self._deliver(merged_payload(self.number))).assert_ok()
        for expected in (f"PR #{self.number}", "Add the thing", HEAD_SHA, "dev"):
            self.assertIn(expected, contents[0])

    async def test_task_without_assignee_is_recorded_and_pm_is_notified(self):
        await self._agent(agent_type="pm")
        task = await self._task("in_review")
        send = AsyncMock(return_value=(1, True))
        with patch(SEND, new=send):
            (await self._deliver(merged_payload(self.number))).assert_ok()
        self.assertEqual("merged", (await Task.find(task.id)).status)
        self.assertEqual(1, send.await_count)

    async def test_redelivery_does_not_notify_twice(self):
        delivery = uuid.uuid4().hex
        await self._agent(agent_type="pm")
        await self._task("in_review")
        send = AsyncMock(return_value=(1, True))
        with patch(SEND, new=send):
            (await self._deliver(merged_payload(self.number), delivery=delivery)).assert_ok()
            second = await self._deliver(merged_payload(self.number), delivery=delivery)
        second.assert_ok()
        self.assertEqual([], second.json()["data"]["tasks"])
        self.assertEqual(1, send.await_count)

    async def test_new_delivery_for_an_already_merged_task_has_no_side_effects(self):
        await self._agent(agent_type="pm")
        await self._task("merged")
        send = AsyncMock(return_value=(1, True))
        with patch(SEND, new=send):
            response = await self._deliver(merged_payload(self.number))
        response.assert_ok()
        self.assertEqual([], response.json()["data"]["tasks"])
        send.assert_not_awaited()

    async def test_closed_without_merge_has_no_side_effects(self):
        task = await self._task("in_review")
        send = AsyncMock(return_value=(1, True))
        with patch(SEND, new=send):
            response = await self._deliver(merged_payload(self.number, merged=False))
        response.assert_ok()
        self.assertEqual("in_review", (await Task.find(task.id)).status)
        send.assert_not_awaited()

    async def test_unknown_pull_request_returns_ok_without_side_effects(self):
        send = AsyncMock(return_value=(1, True))
        with patch(SEND, new=send):
            response = await self._deliver(merged_payload(self.number))
        response.assert_ok()
        self.assertEqual([], response.json()["data"]["tasks"])
        send.assert_not_awaited()

    async def test_same_number_in_another_repository_does_not_match(self):
        task = await TaskFactory.new().create(
            project_id=self.project.id,
            status="in_review",
            pr_number=self.number,
            pr_url=f"https://github.com/Other/repo/pull/{self.number}",
        )
        with patch(SEND, new=AsyncMock(return_value=(1, True))):
            (await self._deliver(merged_payload(self.number))).assert_ok()
        self.assertEqual("in_review", (await Task.find(task.id)).status)

    async def test_bad_signature_is_rejected_before_any_merge_is_recorded(self):
        task = await self._task("in_review")
        body = json.dumps(merged_payload(self.number)).encode()
        response = await self.post(
            URL,
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-GitHub-Event": "pull_request",
                "X-GitHub-Delivery": uuid.uuid4().hex,
                "X-Hub-Signature-256": sign_payload("wrong", body),
            },
        )
        response.assert_status(401)
        self.assertEqual("in_review", (await Task.find(task.id)).status)
