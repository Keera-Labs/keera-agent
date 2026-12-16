import asyncio
import os
from pathlib import Path

from app.infrastructure.services.vcs.git.repository_state import (
    RepositoryKind,
    RepositoryNotReady,
    inspect_repository,
)
from app.services.process import CommandError, run_command

INITIAL_COMMIT_MESSAGE = "chore: initial commit"
COMMIT_TIMEOUT = 30
MAX_DETAIL_LENGTH = 200
LOCK_MARKERS = ("index.lock", "cannot lock ref", "unable to lock")
HOOK_NAMES = ("pre-commit", "prepare-commit-msg", "commit-msg")


class GitIdentityMissing(CommandError):
    def __init__(self):
        super().__init__(
            "Git identity is not configured for this repository. "
            'Set user.name and user.email (for example `git config user.name "Your Name"`) '
            "and try again."
        )


class CommitInProgress(CommandError):
    def __init__(self):
        super().__init__("Another commit is in progress for this repository. Try again.")


class CommitHookRejected(CommandError):
    def __init__(self, output: str):
        super().__init__(f"A git hook rejected the commit: {output}")


class CommitSigningFailed(CommandError):
    def __init__(self):
        super().__init__(
            "Commit signing is enabled and failed. Make the initial commit in your terminal."
        )


class CommitFailed(CommandError):
    def __init__(self, output: str):
        super().__init__(f"The commit failed: {output}" if output else "The commit failed.")


_locks: dict[Path, asyncio.Lock] = {}


def _lock_for(path: Path) -> asyncio.Lock:
    return _locks.setdefault(path.expanduser().resolve(), asyncio.Lock())


def _first_line(output: str) -> str:
    for line in output.splitlines():
        cleaned = "".join(c for c in line if c.isprintable()).strip()
        if cleaned:
            return cleaned[:MAX_DETAIL_LENGTH]
    return ""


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
        async with _lock_for(self.path):
            return await self._create()

    async def _create(self) -> dict:
        state = await inspect_repository(self.path)
        if state.kind == RepositoryKind.NOT_A_REPOSITORY:
            raise RepositoryNotReady(state.blocker)
        if state.kind == RepositoryKind.READY:
            raise RepositoryAlreadyHasCommits()
        await self._require_identity()
        await self._commit()
        head = await run_command(["git", "log", "-1", "--format=%H%x1f%h%x1f%s"], self.path)
        sha, short_sha, subject = head.text.rstrip("\n").split("\x1f", 2)
        return {"sha": sha, "short_sha": short_sha, "subject": subject, "branch": state.branch}

    async def _require_identity(self) -> None:
        identity = await run_command(["git", "var", "GIT_COMMITTER_IDENT"], self.path, timeout=5)
        if not identity.ok:
            raise GitIdentityMissing()

    async def _commit(self) -> None:
        signing = await self._signing_enabled()
        try:
            created = await run_command(
                ["git", "commit", "--allow-empty", "-q", "-m", INITIAL_COMMIT_MESSAGE],
                self.path,
                timeout=COMMIT_TIMEOUT,
            )
        except CommandError as exc:
            if signing:
                raise CommitSigningFailed() from exc
            raise
        if created.ok:
            return
        output = created.output
        if any(marker in output.lower() for marker in LOCK_MARKERS):
            raise CommitInProgress()
        if signing and ("gpg" in output.lower() or "sign" in output.lower()):
            raise CommitSigningFailed()
        if await self._has_commit_hook():
            raise CommitHookRejected(_first_line(output))
        raise CommitFailed(_first_line(output))

    async def _signing_enabled(self) -> bool:
        result = await run_command(
            ["git", "config", "--type=bool", "--get", "commit.gpgsign"], self.path, timeout=5
        )
        return result.text.strip() == "true"

    async def _has_commit_hook(self) -> bool:
        for name in HOOK_NAMES:
            located = await run_command(
                ["git", "rev-parse", "--git-path", f"hooks/{name}"], self.path, timeout=5
            )
            hook = Path(located.text.strip())
            hook = hook if hook.is_absolute() else self.path / hook
            if hook.is_file() and os.access(hook, os.X_OK):
                return True
        return False
