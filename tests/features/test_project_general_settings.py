from fastapi_startkit.masoniteorm.testing import DatabaseTransaction

from databases.factories.project_factory import ProjectFactory
from databases.factories.workspace_factory import WorkspaceFactory
from tests.test_case import TestCase


class TestProjectGeneralSettings(TestCase, DatabaseTransaction):
    async def test_patch_updates_project_general_fields_and_returns_them(self):
        workspace = await WorkspaceFactory.new().create()
        project = await ProjectFactory.new().create(
            last_opened_at="2099-12-01 00:00:00",
            system_prompt=None,
            task_rules="",
            permissions_allow="[]",
            permissions_deny="[]",
        )

        response = await self.patch(
            f"/api/projects/{project.id}",
            json={
                "name": "Renamed Project",
                "workspace_id": workspace.id,
                "color": "#2F6FB0",
                "base_branch": "develop",
                "worktrees_dir": ".worktrees",
            },
        )
        response.assert_ok()
        updated = response.json()
        self.assertEqual(updated["name"], "Renamed Project")
        self.assertEqual(updated["workspace_id"], workspace.id)
        self.assertEqual(updated["color"], "#2F6FB0")
        self.assertEqual(updated["base_branch"], "develop")
        self.assertEqual(updated["worktrees_dir"], ".worktrees")
        self.assertEqual(updated["worktree_copy_paths"], [])

        index_res = await self.get("/api/projects?include_hidden=1")
        index_res.assert_ok()
        by_id = {row["id"]: row for row in index_res.json()}
        self.assertIn(project.id, by_id)
        self.assertEqual(by_id[project.id]["color"], "#2F6FB0")
        self.assertEqual(by_id[project.id]["base_branch"], "develop")
        self.assertEqual(by_id[project.id]["worktrees_dir"], ".worktrees")

    async def test_patch_base_branch_null_resets_override_and_updates_summary(self):
        project = await ProjectFactory.new().create(
            system_prompt=None,
            task_rules="",
            permissions_allow="[]",
            permissions_deny="[]",
        )

        set_res = await self.patch(f"/api/projects/{project.id}", json={"base_branch": "dev"})
        set_res.assert_ok()
        self.assertEqual(set_res.json()["base_branch"], "dev")

        summary_custom = await self.get("/api/settings/summary")
        summary_custom.assert_ok()
        entries_custom = {
            row["project_id"]: row for row in summary_custom.json()["data"]["projects"]
        }
        self.assertEqual(entries_custom[project.id]["sections"]["general"], 1)

        reset_res = await self.patch(f"/api/projects/{project.id}", json={"base_branch": None})
        reset_res.assert_ok()
        self.assertIsNone(reset_res.json()["base_branch"])

        summary_reset = await self.get("/api/settings/summary")
        summary_reset.assert_ok()
        entries_reset = {row["project_id"]: row for row in summary_reset.json()["data"]["projects"]}
        self.assertEqual(entries_reset[project.id]["sections"]["general"], 0)

    async def test_patch_validates_color_and_name(self):
        first = await ProjectFactory.new().create()
        second = await ProjectFactory.new().create()

        bad_color = await self.patch(f"/api/projects/{first.id}", json={"color": "not-a-color"})
        bad_color.assert_status(422)

        empty_name = await self.patch(f"/api/projects/{first.id}", json={"name": "   "})
        empty_name.assert_status(422)

        duplicate_name = await self.patch(f"/api/projects/{first.id}", json={"name": second.name})
        duplicate_name.assert_status(409)

    async def test_patch_skips_path_checks_when_path_is_unchanged(self):
        missing_path = "/nonexistent/keera/project/path"
        project = await ProjectFactory.new().create(
            path=missing_path,
            system_prompt=None,
            task_rules="",
            permissions_allow="[]",
            permissions_deny="[]",
        )

        same_path_res = await self.patch(
            f"/api/projects/{project.id}",
            json={
                "name": "Renamed Without Touching Path",
                "path": missing_path,
                "color": "#0B6E63",
            },
        )
        same_path_res.assert_ok()
        updated = same_path_res.json()
        self.assertEqual(updated["name"], "Renamed Without Touching Path")
        self.assertEqual(updated["path"], missing_path)
        self.assertEqual(updated["color"], "#0B6E63")

        changed_missing_res = await self.patch(
            f"/api/projects/{project.id}",
            json={"path": "/nonexistent/keera/other/path"},
        )
        changed_missing_res.assert_status(422)
