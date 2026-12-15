from fastapi_startkit.masoniteorm.testing import DatabaseTransaction

from app.domain.workflows.models.workflow import Workflow
from tests.test_case import TestCase


class TestWorkflowController(TestCase, DatabaseTransaction):
    async def test_index_lists_builtin_seeded_workflows(self):
        response = await self.get("/api/workflows")
        response.assert_ok()

        rows = response.json()["data"]
        by_slug = {row["attributes"]["slug"]: row["attributes"] for row in rows}
        self.assertIn("full", by_slug)
        self.assertIn("quick", by_slug)
        self.assertIn("direct", by_slug)
        self.assertTrue(by_slug["full"]["is_builtin"])
        self.assertTrue(by_slug["full"]["is_default"])
        self.assertEqual(len(by_slug["full"]["steps"]), 5)
        self.assertEqual(len(by_slug["quick"]["steps"]), 3)
        self.assertEqual(len(by_slug["direct"]["steps"]), 1)

    async def test_store_update_and_delete_custom_workflow(self):
        created_ids: list[int] = []
        try:
            create_response = await self.post(
                "/api/workflows",
                json={
                    "name": "Security Gate",
                    "description": "Extra security review before merge.",
                    "steps": [
                        {
                            "id": "build",
                            "name": "Build",
                            "role": "Software Engineer",
                            "pass_condition": "tests pass",
                            "fail_action": None,
                        },
                        {
                            "id": "sec",
                            "name": "Security",
                            "role": "Code Reviewer",
                            "pass_condition": "security checks pass",
                            "fail_action": "back to Build",
                        },
                    ],
                },
            )
            create_response.assert_ok()
            created = create_response.json()["data"]
            workflow_id = int(created["id"])
            created_ids.append(workflow_id)
            attrs = created["attributes"]
            self.assertEqual(attrs["name"], "Security Gate")
            self.assertEqual(attrs["slug"], "security-gate")
            self.assertFalse(attrs["is_builtin"])
            self.assertFalse(attrs["is_default"])
            self.assertEqual(len(attrs["steps"]), 2)

            update_response = await self.patch(
                f"/api/workflows/{workflow_id}",
                json={
                    "name": "Security Gate v2",
                    "steps": [
                        {
                            "id": "build",
                            "name": "Build",
                            "role": "Software Engineer",
                            "pass_condition": "all checks green",
                            "fail_action": "ask me",
                        }
                    ],
                },
            )
            update_response.assert_ok()
            updated_attrs = update_response.json()["data"]["attributes"]
            self.assertEqual(updated_attrs["name"], "Security Gate v2")
            self.assertEqual(len(updated_attrs["steps"]), 1)
            self.assertEqual(updated_attrs["steps"][0]["pass_condition"], "all checks green")

            delete_response = await self.delete(f"/api/workflows/{workflow_id}")
            delete_response.assert_status(204)
            created_ids.remove(workflow_id)

            missing = await Workflow.find(workflow_id)
            self.assertIsNone(missing)
        finally:
            for wid in created_ids:
                existing = await Workflow.find(wid)
                if existing is not None:
                    await existing.delete()

    async def test_cannot_delete_builtin_workflow(self):
        full = await Workflow.where("slug", "full").first()
        self.assertIsNotNone(full)

        response = await self.delete(f"/api/workflows/{full.id}")
        response.assert_status(409)
        self.assertIn("Built-in", response.json()["error"])

    async def test_store_rejects_empty_steps_and_duplicate_slug(self):
        empty_response = await self.post(
            "/api/workflows",
            json={"name": "Empty Workflow", "steps": []},
        )
        empty_response.assert_status(422)

        dup_response = await self.post(
            "/api/workflows",
            json={
                "name": "Duplicate Full",
                "slug": "full",
                "steps": [
                    {
                        "id": "build",
                        "name": "Build",
                        "role": "Software Engineer",
                        "pass_condition": "tests pass",
                    }
                ],
            },
        )
        dup_response.assert_status(409)
