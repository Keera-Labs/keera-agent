from fastapi_startkit.masoniteorm.testing import DatabaseTransaction

from app.domain.workflows.actions.workflow_seed_action import WorkflowSeedAction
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

    async def test_seed_action_is_idempotent_and_preserves_custom_default(self):
        custom_id: int | None = None
        full = await Workflow.where("slug", "full").first()
        self.assertIsNotNone(full)
        try:
            create_response = await self.post(
                "/api/workflows",
                json={
                    "name": "Custom Default Seed Check",
                    "slug": "custom-default-seed-check",
                    "is_default": True,
                    "steps": [
                        {
                            "id": "build",
                            "name": "Build",
                            "role": "Software Engineer",
                            "pass_condition": "tests pass",
                            "fail_action": None,
                        }
                    ],
                },
            )
            create_response.assert_ok()
            custom_id = int(create_response.json()["data"]["id"])

            seeded = await WorkflowSeedAction.prepare().handle()
            self.assertEqual(seeded, [])

            for slug in ("full", "quick", "direct"):
                matches = await Workflow.where("slug", slug).get()
                self.assertEqual(len(matches), 1)

            refreshed_custom = await Workflow.find(custom_id)
            refreshed_full = await Workflow.find(full.id)
            self.assertTrue(bool(refreshed_custom.is_default))
            self.assertFalse(bool(refreshed_full.is_default))
        finally:
            if custom_id is not None:
                await self.delete(f"/api/workflows/{custom_id}")
            await Workflow.where("is_default", True).update({"is_default": False})
            await Workflow.where("id", full.id).update({"is_default": True})

    async def test_store_and_update_reject_blank_step_fields_and_blank_slug(self):
        cases = [
            {
                "id": "s1",
                "name": "   ",
                "role": "Software Engineer",
                "pass_condition": "tests pass",
            },
            {
                "id": "s1",
                "name": "Build",
                "role": "  ",
                "pass_condition": "tests pass",
            },
            {
                "id": "s1",
                "name": "Build",
                "role": "Software Engineer",
                "pass_condition": "",
            },
        ]
        for step in cases:
            response = await self.post(
                "/api/workflows",
                json={"name": "Invalid Step Workflow", "steps": [step]},
            )
            response.assert_status(422)
            body = response.json()
            self.assertTrue(body["error"])
            self.assertEqual(body["errors"]["error"], body["error"])

        custom_id: int | None = None
        try:
            create_response = await self.post(
                "/api/workflows",
                json={
                    "name": "Slug Validation Target",
                    "slug": "slug-validation-target",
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
            create_response.assert_ok()
            custom_id = int(create_response.json()["data"]["id"])

            blank_slug_response = await self.patch(
                f"/api/workflows/{custom_id}",
                json={"slug": "   "},
            )
            blank_slug_response.assert_status(422)
            body = blank_slug_response.json()
            self.assertTrue(body["error"])
            self.assertEqual(body["errors"]["error"], body["error"])
        finally:
            if custom_id is not None:
                await self.delete(f"/api/workflows/{custom_id}")

    async def test_default_workflow_switching_unsetting_and_delete_fallback(self):
        custom_id: int | None = None
        full = await Workflow.where("slug", "full").first()
        self.assertIsNotNone(full)
        try:
            create_response = await self.post(
                "/api/workflows",
                json={
                    "name": "Default Switch Workflow",
                    "slug": "default-switch-workflow",
                    "is_default": False,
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
            create_response.assert_ok()
            custom_id = int(create_response.json()["data"]["id"])

            promote_response = await self.patch(
                f"/api/workflows/{custom_id}",
                json={"is_default": True},
            )
            promote_response.assert_ok()
            self.assertTrue(promote_response.json()["data"]["attributes"]["is_default"])
            refreshed_full = await Workflow.find(full.id)
            self.assertFalse(bool(refreshed_full.is_default))

            unset_response = await self.patch(
                f"/api/workflows/{custom_id}",
                json={"is_default": False},
            )
            unset_response.assert_status(422)
            unset_body = unset_response.json()
            self.assertTrue(unset_body["error"])
            self.assertEqual(unset_body["errors"]["error"], unset_body["error"])

            delete_response = await self.delete(f"/api/workflows/{custom_id}")
            delete_response.assert_status(204)
            custom_id = None

            fallback_default = await Workflow.where("is_default", True).first()
            self.assertIsNotNone(fallback_default)
            self.assertTrue(bool(fallback_default.is_builtin))
        finally:
            if custom_id is not None:
                await self.delete(f"/api/workflows/{custom_id}")
            await Workflow.where("is_default", True).update({"is_default": False})
            await Workflow.where("id", full.id).update({"is_default": True})

    async def test_cannot_change_builtin_workflow_slug(self):
        full = await Workflow.where("slug", "full").first()
        self.assertIsNotNone(full)

        conflict_response = await self.patch(
            f"/api/workflows/{full.id}",
            json={"slug": "renamed-full"},
        )
        conflict_response.assert_status(409)
        self.assertEqual(
            conflict_response.json()["error"],
            "Built-in workflow slugs cannot be changed.",
        )

        refreshed = await Workflow.find(full.id)
        self.assertEqual(refreshed.slug, "full")

        same_slug_response = await self.patch(
            f"/api/workflows/{full.id}",
            json={"slug": "full"},
        )
        same_slug_response.assert_ok()
        self.assertEqual(same_slug_response.json()["data"]["attributes"]["slug"], "full")
