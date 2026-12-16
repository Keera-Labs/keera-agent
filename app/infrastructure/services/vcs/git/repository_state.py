from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from app.services.process import CommandError, run_command


class RepositoryKind(StrEnum):
    NOT_A_REPOSITORY = "not_a_repository"
    NO_COMMITS = "no_commits"
    READY = "ready"


NO_COMMITS_MESSAGE = (
    "This repository has no commits yet. Make an initial commit to enable agent worktrees "
    "and diffs (use Create initial commit in Source Control, or the create_initial_commit tool)."
)
NOT_A_REPOSITORY_MESSAGE = (
    "This project directory is not a git repository. Run `git init` and make an initial commit "
    "to enable agent worktrees and diffs."
)


class RepositoryNotReady(CommandError):
    pass


@dataclass(frozen=True)
class RepositoryState:
    kind: RepositoryKind
    branch: str | None = None
    detached: bool = False

    @property
    def is_repository(self) -> bool:
        return self.kind != RepositoryKind.NOT_A_REPOSITORY

    @property
    def has_commits(self) -> bool:
        return self.kind == RepositoryKind.READY

    @property
    def blocker(self) -> str | None:
        if self.kind == RepositoryKind.NOT_A_REPOSITORY:
            return NOT_A_REPOSITORY_MESSAGE
        if self.kind == RepositoryKind.NO_COMMITS:
            return NO_COMMITS_MESSAGE
        return None


async def _git_output(path: Path, *args: str) -> str | None:
    try:
        result = await run_command(["git", *args], path, timeout=5)
    except CommandError:
        return None
    return result.text.strip() if result.ok else None


async def inspect_repository(path: str | Path) -> RepositoryState:
    root = Path(path).expanduser()
    if await _git_output(root, "rev-parse", "--is-inside-work-tree") != "true":
        return RepositoryState(RepositoryKind.NOT_A_REPOSITORY)
    branch = await _git_output(root, "symbolic-ref", "--quiet", "--short", "HEAD")
    has_commits = await _git_output(root, "rev-parse", "--verify", "--quiet", "HEAD") is not None
    kind = RepositoryKind.READY if has_commits else RepositoryKind.NO_COMMITS
    return RepositoryState(kind, branch=branch, detached=branch is None and has_commits)


async def ensure_worktree_base(path: str | Path) -> RepositoryState:
    state = await inspect_repository(path)
    if state.blocker:
        raise RepositoryNotReady(state.blocker)
    return state
