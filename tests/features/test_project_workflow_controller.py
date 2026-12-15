from fastapi_startkit.masoniteorm.testing import DatabaseTransaction

from app.domain.workflows.models.project_workflow import ProjectWorkflow
from app.domain.workflows.models.workflow import Workflow
from databases.factories.project_factory import ProjectFactory
from tests.test_case import TestCase


class TestProjectWorkflowController(TestCase, DatabaseTransaction):
    async def test_show_returns_global_default_when_project_has_no_override(self):
        project = await ProjectFactory.new().create()

        response = await self.get(f"/api/projects/{project.id}/workflow")
        response.assert_ok()

        data = response.json()["data"]
        self.assertEqual(data["project_id"], project.id)
        self.assertEqual(data["mode"], "global")
        self.assertEqual(data["source"], "global")
        self.assertFalse(data["is_override"])
        self.assertEqual(data["workflow_slug"], "full")
        self.assertEqual(len(data["steps"]), 5)

    async def test_put_global_override_custom_steps_and_delete_reset(self):
        project = await ProjectFactory.new().create()
        quick = await Workflow.where("slug", "quick").first()
        self.assertIsNotNone(quick)

        try:
            select_global = await self.put(
                f"/api/projects/{project.id}/workflow",
                json={"mode": "global", "workflow_id": int(quick.id)},
            )
            select_global.assert_ok()
            global_data = select_global.json()["data"]
            self.assertEqual(global_data["mode"], "global")
            self.assertEqual(global_data["workflow_slug"], "quick")
            self.assertTrue(global_data["is_override"])
            self.assertEqual(len(global_data["steps"]), 3)

            summary_resp = await self.get("/api/settings/summary")
            summary_resp.assert_ok()
            entries = {row["project_id"]: row for row in summary_resp.json()["data"]["projects"]}
            self.assertEqual(entries[project.id]["sections"]["workflow"], 1)

            custom_steps = [
                {
                    "id": "build",
                    "name": "Build",
                    "role": "Software Engineer",
                    "pass_condition": "tests pass",
                    "fail_action": None,
                },
                {
                    "id": "qa",
                    "name": "QA",
                    "role": "QA",
                    "pass_condition": "QA signs off",
                    "fail_action": "back to Build",
                },
            ]
            set_custom = await self.put(
                f"/api/projects/{project.id}/workflow",
                json={
                    "mode": "custom",
                    "workflow_id": int(quick.id),
                    "custom_steps": custom_steps,
                },
            )
            set_custom.assert_ok()
            custom_data = set_custom.json()["data"]
            self.assertEqual(custom_data["mode"], "custom")
            self.assertEqual(custom_data["source"], "custom")
            self.assertTrue(custom_data["is_override"])
            self.assertEqual(custom_data["workflow_slug"], "quick")
            self.assertEqual(len(custom_data["steps"]), 2)
            self.assertEqual(custom_data["steps"][1]["name"], "QA")

            reset_resp = await self.delete(f"/api/projects/{project.id}/workflow")
            reset_resp.assert_status(204)

            override_row = await ProjectWorkflow.where("project_id", project.id).first()
            self.assertIsNone(override_row)

            after_reset = await self.get(f"/api/projects/{project.id}/workflow")
            after_reset.assert_ok()
            reset_data = after_reset.json()["data"]
            self.assertEqual(reset_data["mode"], "global")
            self.assertFalse(reset_data["is_override"])
            self.assertEqual(reset_data["workflow_slug"], "full")
        finally:
            row = await ProjectWorkflow.where("project_id", project.id).first()
            if row is not None:
                await row.delete()

    async def test_put_custom_requires_non_empty_steps(self):
        project = await ProjectFactory.new().create()

        response = await self.put(
            f"/api/projects/{project.id}/workflow",
            json={"mode": "custom", "custom_steps": []},
        )
        response.assert_status(422)

    async def test_missing_project_returns_404(self):
        response = await self.get("/api/projects/999999999/workflow")
        response.assert_status(404)
