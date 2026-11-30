import json

from fastapi_startkit import Config

from app.infrastructure.services.code_host.github_webhook import sign_payload
from tests.test_case import TestCase

URL = "/api/github/webhook"
SECRET = "webhook-test-secret"


class TestGithubWebhookController(TestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.original_secret = Config.get("fastapi.github_webhook_secret")
        Config.set("fastapi.github_webhook_secret", SECRET)

    async def asyncTearDown(self):
        Config.set("fastapi.github_webhook_secret", self.original_secret)
        await super().asyncTearDown()

    async def _deliver(self, event: str, payload: dict, signature: str | None = None):
        body = json.dumps(payload).encode()
        headers = {
            "Content-Type": "application/json",
            "X-GitHub-Event": event,
            "X-GitHub-Delivery": "delivery-1",
            "X-Hub-Signature-256": signature or sign_payload(SECRET, body),
        }
        return await self.post(URL, content=body, headers=headers)

    async def test_ping_with_valid_signature_returns_ok(self):
        response = await self._deliver("ping", {"zen": "Keep it logically awesome."})
        response.assert_ok()
        self.assertEqual("ping", response.json()["data"]["event"])

    async def test_unhandled_event_with_valid_signature_returns_ok(self):
        response = await self._deliver("push", {"ref": "refs/heads/dev"})
        response.assert_ok()

    async def test_missing_signature_is_rejected(self):
        response = await self.post(URL, json={"zen": "x"}, headers={"X-GitHub-Event": "ping"})
        response.assert_status(401)
        self.assertEqual("Invalid webhook signature.", response.json()["error"])

    async def test_wrong_signature_is_rejected(self):
        response = await self._deliver("ping", {"zen": "x"}, signature=sign_payload("other", b"{}"))
        response.assert_status(401)

    async def test_signature_without_prefix_is_rejected(self):
        body = json.dumps({"zen": "x"}).encode()
        bare = sign_payload(SECRET, body).removeprefix("sha256=")
        response = await self._deliver("ping", {"zen": "x"}, signature=bare)
        response.assert_status(401)

    async def test_unconfigured_secret_rejects_every_delivery(self):
        Config.set("fastapi.github_webhook_secret", "")
        body = json.dumps({"zen": "x"}).encode()
        response = await self._deliver("ping", {"zen": "x"}, signature=sign_payload("", body))
        response.assert_status(401)
