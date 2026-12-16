import tempfile

from fastapi_startkit.masoniteorm.testing import DatabaseTransaction

from app.mcp.tools import CreateInitialCommitTool, SpawnAgentTool
from app.models.Agent import Agent
from databases.factories.agent_factory import AgentFactory
from databases.factories.project_factory import ProjectFactory
from tests.features.git_test_repo import GitTestRepo, without_git_identity
from tests.test_case import TestCase


def _text(response) -> str:
    return response.to_content()[0]["text"]


class TestSpawnAgentRepositoryState(TestCase, DatabaseTransaction):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.repo = GitTestRepo(self).init()
        self.project = await ProjectFactory.new().create(path=str(self.repo.root))

    async def _spawn(self, **overrides) -> str:
        arguments = {
            "project_path": self.project.path,
            "name": "Worker",
            "agent_type": "software_engineer",
            "complexity": "medium",
            **overrides,
        }
        return _text(await SpawnAgentTool().handle(arguments))

    async def _agent_count(self) -> int:
        return await Agent.where("project_id", self.project.id).count()

    async def test_spawn_is_refused_without_creating_an_agent_when_repository_has_no_commits(self):
        text = await self._spawn()

        assert text.startswith("Error:")
        assert "no commits yet" in text
        assert await self._agent_count() == 0

    async def test_spawn_is_refused_when_directory_is_not_a_repository(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        project = await ProjectFactory.new().create(path=directory.name)

        text = await self._spawn(project_path=project.path)

        assert "not a git repository" in text
        assert await Agent.where("project_id", project.id).count() == 0

    async def test_pm_agents_do_not_need_a_worktree_base(self):
        text = await self._spawn(agent_type="pm")

        assert "created" in text
        assert await self._agent_count() == 1

    async def test_initial_commit_tool_unblocks_spawning(self):
        created = _text(await CreateInitialCommitTool().handle({"project_path": self.project.path}))
        assert "Created initial commit" in created and "main" in created

        text = await self._spawn()

        assert "created" in text
        assert await self._agent_count() == 1

    async def test_initial_commit_tool_reports_missing_identity(self):
        without_git_identity(self, self.repo)

        text = _text(await CreateInitialCommitTool().handle({"project_path": self.project.path}))

        assert text.startswith("Error:") and "user.name" in text

    async def test_trigger_is_409_for_a_repository_without_commits(self):
        agent = await AgentFactory.new().create(project_id=self.project.id, name="Bot")

        response = await self.post(f"/api/agents/{agent.id}/trigger", json={"message": "go"})

        response.assert_status(409)
        assert "no commits yet" in response.json()["error"]


class TestAgentCreationEndpointsRepositoryState(TestCase, DatabaseTransaction):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.repo = GitTestRepo(self).init()
        self.project = await ProjectFactory.new().create(path=str(self.repo.root))
        self.payload = {"name": "Worker", "complexity": "medium", "agent_type": "software_engineer"}

    async def _agent_count(self) -> int:
        return await Agent.where("project_id", self.project.id).count()

    async def test_store_is_409_and_creates_no_row_without_commits(self):
        response = await self.post(f"/api/projects/{self.project.id}/agents", json=self.payload)

        response.assert_status(409)
        assert "no commits yet" in response.json()["error"]
        assert await self._agent_count() == 0

    async def test_spawn_is_409_and_creates_no_row_without_commits(self):
        response = await self.post(
            f"/api/projects/{self.project.id}/agents/spawn", json=self.payload
        )

        response.assert_status(409)
        assert "no commits yet" in response.json()["error"]
        assert await self._agent_count() == 0

    async def test_pm_agent_can_be_stored_without_commits(self):
        response = await self.post(
            f"/api/projects/{self.project.id}/agents", json={**self.payload, "agent_type": "pm"}
        )

        response.assert_ok()
        assert await self._agent_count() == 1

    async def test_endpoints_accept_a_repository_with_commits(self):
        self.repo.write("a.txt", "a\n")
        self.repo.commit_all()

        stored = await self.post(f"/api/projects/{self.project.id}/agents", json=self.payload)
        spawned = await self.post(
            f"/api/projects/{self.project.id}/agents/spawn", json=self.payload
        )

        stored.assert_ok()
        spawned.assert_ok()


class TestHeadlessSpawnRepositoryState(TestCase, DatabaseTransaction):
    async def test_agent_is_marked_needs_input_with_the_reason(self):
        from app.controllers.agent_trigger_controller import _spawn_headless_agent

        repo = GitTestRepo(self).init()
        project = await ProjectFactory.new().create(path=str(repo.root))
        created = await AgentFactory.new().create(project_id=project.id, name="Bot")
        agent = await Agent.find(created.id)

        await _spawn_headless_agent(agent, project, str(repo.root), "go")

        fresh = await Agent.find(agent.id)
        assert fresh.status == "needs_input"
        assert fresh.attention_kind == "permission"
        assert "no commits yet" in fresh.attention_prompt
        assert fresh.session_id is None
