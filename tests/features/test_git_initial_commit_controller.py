import asyncio
import tempfile
from pathlib import Path
from unittest import mock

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


class TestInitialCommitFailures(TestCase, DatabaseTransaction):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.repo = GitTestRepo(self).init()
        self.project = await ProjectFactory.new().create(path=str(self.repo.root))
        self.url = f"/api/projects/{self.project.id}/git/initial-commit"

    def _script(self, name: str, body: str) -> Path:
        script = self.repo.base / name
        script.write_text(f"#!/bin/sh\n{body}\n")
        script.chmod(0o755)
        return script

    async def test_concurrent_commit_lock_is_a_friendly_409(self):
        (self.repo.root / ".git" / "index.lock").write_text("")

        response = await self.post(self.url)

        response.assert_status(409)
        assert response.json()["detail"] == (
            "Another commit is in progress for this repository. Try again."
        )

    async def test_rejecting_hook_is_reported_with_its_first_line(self):
        hook = self.repo.root / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\necho '\x1b[31mlint failed\x1b[0m'\necho second line\nexit 1\n")
        hook.chmod(0o755)

        response = await self.post(self.url)

        response.assert_status(409)
        detail = response.json()["detail"]
        assert detail.startswith("A git hook rejected the commit: ")
        assert "lint failed" in detail and "second line" not in detail and "\x1b" not in detail

    async def test_failing_signing_program_is_reported(self):
        self.repo.git("config", "commit.gpgsign", "true")
        self.repo.git("config", "gpg.program", str(self._script("gpg-fail", "exit 1")))

        response = await self.post(self.url)

        response.assert_status(409)
        assert "Commit signing is enabled and failed" in response.json()["detail"]
        assert self.repo.git("config", "--get", "commit.gpgsign").strip() == "true"

    async def test_hanging_signing_program_times_out_instead_of_hanging(self):
        self.repo.git("config", "commit.gpgsign", "true")
        self.repo.git("config", "gpg.program", str(self._script("gpg-hang", "sleep 30")))

        with mock.patch("app.actions.create_initial_commit_action.COMMIT_TIMEOUT", 1):
            response = await self.post(self.url)

        response.assert_status(409)
        assert "make the initial commit in your terminal" in response.json()["detail"].lower()


class TestConcurrentInitialCommits(TestCase, DatabaseTransaction):
    CALLS = 6

    async def _race(self, repo: GitTestRepo) -> list[int]:
        project = await ProjectFactory.new().create(path=str(repo.root))
        url = f"/api/projects/{project.id}/git/initial-commit"
        responses = await asyncio.gather(*(self.post(url) for _ in range(self.CALLS)))
        return sorted(r.status_code for r in responses)

    async def test_fresh_repository_gets_exactly_one_commit(self):
        repo = GitTestRepo(self).init()

        statuses = await self._race(repo)

        assert statuses == [201] + [409] * (self.CALLS - 1)
        assert repo.git("rev-list", "--count", "HEAD").strip() == "1"

    async def test_orphan_branch_gets_exactly_one_commit(self):
        repo = GitTestRepo(self).init()
        repo.write("a.txt", "a\n")
        repo.commit_all()
        repo.git("checkout", "-q", "--orphan", "fresh")

        statuses = await self._race(repo)

        assert statuses == [201] + [409] * (self.CALLS - 1)
        assert repo.git("rev-list", "--count", "fresh").strip() == "1"
        assert repo.git("rev-list", "--count", "main").strip() == "1"
