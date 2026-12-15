import json
import subprocess
import tempfile

from fastapi_startkit.masoniteorm.testing import DatabaseTransaction

from databases.factories.agent_template_factory import AgentTemplateFactory
from databases.factories.project_factory import ProjectFactory
from tests.test_case import TestCase


class TestSettingsSummaryController(TestCase, DatabaseTransaction):
    async def test_summary_returns_zero_when_project_has_no_overrides(self):
        project = await ProjectFactory.new().create(
            system_prompt=None,
            task_rules="",
            permissions_allow="[]",
            permissions_deny="[]",
        )

        response = await self.get("/api/settings/summary")
        response.assert_ok()

        entries = {row["project_id"]: row for row in response.json()["data"]["projects"]}
        self.assertIn(project.id, entries)
        entry = entries[project.id]
        self.assertEqual(entry["slug"], project.slug)
        self.assertEqual(entry["custom_count"], 0)
        self.assertEqual(entry["sections"]["general"], 0)
        self.assertEqual(entry["sections"]["agents"], 0)

    async def test_summary_counts_general_and_agent_template_overrides(self):
        project = await ProjectFactory.new().create(
            system_prompt="Project specific rules",
            task_rules="Always run tests",
            permissions_allow=json.dumps(["Bash(pytest)"]),
            permissions_deny="[]",
        )
        await AgentTemplateFactory.new().create(
            name="Project Engineer Override",
            agent_type="software_engineer",
            model="claude-sonnet-5",
            plan_mode=False,
            is_builtin=False,
            project_id=project.id,
            source_template_id=None,
        )
        await AgentTemplateFactory.new().create(
            name="Project QA Override",
            agent_type="qa",
            model="claude-sonnet-5",
            plan_mode=False,
            is_builtin=False,
            project_id=project.id,
            source_template_id=None,
        )

        response = await self.get("/api/settings/summary")
        response.assert_ok()

        entries = {row["project_id"]: row for row in response.json()["data"]["projects"]}
        entry = entries[project.id]
        self.assertEqual(entry["sections"]["general"], 3)
        self.assertEqual(entry["sections"]["agents"], 2)
        self.assertEqual(entry["custom_count"], 5)

    async def test_settings_page_does_not_pass_top_level_project_prop(self):
        project = await ProjectFactory.new().create()

        response = await self.get(
            f"/settings?project={project.slug}&section=general",
            headers={"X-Inertia": "true", "X-Inertia-Version": ""},
        )
        response.assert_ok()
        payload = response.json()
        self.assertEqual(payload["component"], "settings/Index")
        self.assertNotIn("project", payload["props"])

    async def test_validate_path_detects_git_repository(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            subprocess.run(
                ["git", "-C", tmpdir, "init", "-b", "main"],
                check=True,
                capture_output=True,
            )
            subprocess.run(
                [
                    "git",
                    "-C",
                    tmpdir,
                    "remote",
                    "add",
                    "origin",
                    "https://github.com/acme/demo.git",
                ],
                check=True,
                capture_output=True,
            )

            response = await self.get(f"/api/validate-path?path={tmpdir}")
            response.assert_ok()
            body = response.json()
            self.assertTrue(body["exists"])
            self.assertTrue(body["is_git"])
            self.assertEqual(body["branch"], "main")
            self.assertEqual(body["remote"], "github.com/acme/demo")

    async def test_validate_path_handles_non_git_directory(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            response = await self.get(f"/api/validate-path?path={tmpdir}")
            response.assert_ok()
            body = response.json()
            self.assertTrue(body["exists"])
            self.assertFalse(body["is_git"])
            self.assertIsNone(body["branch"])
            self.assertIsNone(body["remote"])
