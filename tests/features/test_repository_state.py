import tempfile
from pathlib import Path

from fastapi_startkit.masoniteorm.testing import DatabaseTransaction

from app.infrastructure.services.vcs.git.probe import probe_git_directory
from app.infrastructure.services.vcs.git.repository_state import (
    RepositoryKind,
    RepositoryNotReady,
    ensure_worktree_base,
    inspect_repository,
)
from tests.features.git_test_repo import GitTestRepo
from tests.test_case import TestCase


class TestRepositoryState(TestCase, DatabaseTransaction):
    async def test_plain_directory_is_not_a_repository(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)

        state = await inspect_repository(directory.name)

        assert state.kind == RepositoryKind.NOT_A_REPOSITORY
        assert not state.is_repository
        assert "not a git repository" in state.blocker

    async def test_repository_without_commits_reports_its_branch(self):
        repo = GitTestRepo(self).init()

        state = await inspect_repository(repo.root)

        assert state.kind == RepositoryKind.NO_COMMITS
        assert state.branch == "main"
        assert state.is_repository and not state.has_commits
        assert "no commits yet" in state.blocker

    async def test_repository_with_commits_is_ready(self):
        repo = GitTestRepo(self).init()
        repo.write("a.txt", "a\n")
        repo.commit_all()

        state = await inspect_repository(repo.root)

        assert state.kind == RepositoryKind.READY
        assert state.branch == "main"
        assert state.blocker is None
        assert (await ensure_worktree_base(repo.root)) == state

    async def test_orphan_branch_is_unborn_even_though_the_repository_has_commits(self):
        repo = GitTestRepo(self).init()
        repo.write("a.txt", "a\n")
        repo.commit_all()
        repo.git("checkout", "-q", "--orphan", "fresh")

        state = await inspect_repository(repo.root)

        assert state.kind == RepositoryKind.NO_COMMITS
        assert state.branch == "fresh"

    async def test_detached_head_has_commits_but_no_branch(self):
        repo = GitTestRepo(self).init()
        repo.write("a.txt", "a\n")
        sha = repo.commit_all()
        repo.git("checkout", "-q", "--detach", sha)

        state = await inspect_repository(repo.root)

        assert state.kind == RepositoryKind.READY
        assert state.detached
        assert state.branch is None

    async def test_ensure_worktree_base_raises_for_a_repository_without_commits(self):
        repo = GitTestRepo(self).init()

        with self.assertRaises(RepositoryNotReady) as raised:
            await ensure_worktree_base(repo.root)

        assert "no commits yet" in raised.exception.message

    async def test_missing_directory_is_not_a_repository(self):
        state = await inspect_repository(Path(tempfile.gettempdir()) / "keera-missing-dir")

        assert state.kind == RepositoryKind.NOT_A_REPOSITORY

    async def test_probe_reports_has_commits(self):
        repo = GitTestRepo(self).init()

        empty = await probe_git_directory(str(repo.root))
        repo.write("a.txt", "a\n")
        repo.commit_all()
        committed = await probe_git_directory(str(repo.root))

        assert (empty.is_git, empty.branch, empty.has_commits) == (True, "main", False)
        assert (committed.is_git, committed.branch, committed.has_commits) == (True, "main", True)
