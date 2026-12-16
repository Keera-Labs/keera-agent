from pathlib import Path

from app.infrastructure.services.vcs.git.repository_state import (
    RepositoryKind,
    RepositoryNotReady,
    inspect_repository,
)
from app.services.process import CommandError, run_command

INITIAL_COMMIT_MESSAGE = "chore: initial commit"
WRITE_TIMEOUT = 120


class GitIdentityMissing(CommandError):
    def __init__(self):
        super().__init__(
            "Git identity is not configured for this repository. "
            'Set user.name and user.email (for example `git config user.name "Your Name"`) '
            "and try again."
        )


class RepositoryAlreadyHasCommits(CommandError):
    def __init__(self):
        super().__init__("This repository already has commits.")


class CreateInitialCommitAction:
    def __init__(self, path: Path):
        self.path = path

    @staticmethod
    def prepare(path: Path) -> "CreateInitialCommitAction":
        return CreateInitialCommitAction(path)

    async def execute(self) -> dict:
        state = await inspect_repository(self.path)
        if state.kind == RepositoryKind.NOT_A_REPOSITORY:
            raise RepositoryNotReady(state.blocker)
        if state.kind == RepositoryKind.READY:
            raise RepositoryAlreadyHasCommits()
        await self._require_identity()
        created = await run_command(
            ["git", "commit", "--allow-empty", "-q", "-m", INITIAL_COMMIT_MESSAGE],
            self.path,
            timeout=WRITE_TIMEOUT,
        )
        if not created.ok:
            raise CommandError(created.output or "git commit failed", created.stderr)
        head = await run_command(["git", "log", "-1", "--format=%H%x1f%h%x1f%s"], self.path)
        sha, short_sha, subject = head.text.rstrip("\n").split("\x1f", 2)
        return {"sha": sha, "short_sha": short_sha, "subject": subject, "branch": state.branch}

    async def _require_identity(self) -> None:
        identity = await run_command(["git", "var", "GIT_COMMITTER_IDENT"], self.path, timeout=5)
        if not identity.ok:
            raise GitIdentityMissing()
