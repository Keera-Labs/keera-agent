import tempfile

from fastapi_startkit.masoniteorm.testing import DatabaseTransaction

from databases.factories.project_factory import ProjectFactory
from tests.features.git_test_repo import GitTestRepo, without_git_identity
from tests.test_case import TestCase


class TestGitInitialCommitController(TestCase, DatabaseTransaction):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.repo = GitTestRepo(self).init()
        self.project = await ProjectFactory.new().create(path=str(self.repo.root))

    @property
    def url(self) -> str:
        return f"/api/projects/{self.project.id}/git/initial-commit"

    async def test_creates_an_empty_commit_without_staging_anything(self):
        self.repo.write("notes.txt", "keep me untracked\n")

        response = await self.post(self.url)

        response.assert_status(201)
        body = response.json()
        assert body["subject"] == "chore: initial commit"
        assert body["branch"] == "main"
        assert body["sha"] == self.repo.git("rev-parse", "HEAD").strip()
        assert self.repo.git("ls-tree", "-r", "--name-only", "HEAD").strip() == ""
        assert self.repo.git("status", "--porcelain").strip() == "?? notes.txt"

    async def test_new_commit_lets_worktrees_be_created(self):
        await self.post(self.url)

        self.repo.add_worktree(".claude/worktrees/agent-1", "worktree-agent-1")

    async def test_missing_identity_is_409_and_creates_nothing(self):
        without_git_identity(self, self.repo)

        response = await self.post(self.url)

        response.assert_status(409)
        assert "user.name" in response.json()["detail"]
        state = await self.get(f"/api/projects/{self.project.id}/git/status")
        assert state.json()["has_commits"] is False

    async def test_repository_with_commits_is_409(self):
        self.repo.write("a.txt", "a\n")
        self.repo.commit_all()

        response = await self.post(self.url)

        response.assert_status(409)
        assert "already has commits" in response.json()["detail"]

    async def test_directory_that_is_not_a_repository_is_409(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        project = await ProjectFactory.new().create(path=directory.name)

        response = await self.post(f"/api/projects/{project.id}/git/initial-commit")

        response.assert_status(409)
        assert "not a git repository" in response.json()["detail"]
