from dataclasses import dataclass
from pathlib import Path

from app.infrastructure.services.vcs.git.repository_state import inspect_repository
from app.services.process import CommandError, run_command


@dataclass(frozen=True)
class GitProbeResult:
    is_git: bool
    branch: str | None
    remote: str | None
    has_commits: bool = False


async def _run_git(path: str, args: list[str]) -> str | None:
    try:
        result = await run_command(["git", *args], Path(path), timeout=2)
    except CommandError:
        return None
    if not result.ok:
        return None
    output = result.text.strip()
    return output or None


def _format_remote(url: str | None) -> str | None:
    if not url:
        return None
    cleaned = url.strip()
    if cleaned.endswith(".git"):
        cleaned = cleaned[:-4]
    if cleaned.startswith("git@") and ":" in cleaned:
        host, repo = cleaned[4:].split(":", 1)
        return f"{host}/{repo}"
    for prefix in ("https://", "http://", "ssh://"):
        if cleaned.startswith(prefix):
            return cleaned[len(prefix) :]
    return cleaned


async def probe_git_directory(path: str) -> GitProbeResult:
    state = await inspect_repository(path)
    if not state.is_repository:
        return GitProbeResult(is_git=False, branch=None, remote=None)
    branch = state.branch or await _run_git(path, ["rev-parse", "--abbrev-ref", "HEAD"])
    remote = _format_remote(await _run_git(path, ["remote", "get-url", "origin"]))
    return GitProbeResult(is_git=True, branch=branch, remote=remote, has_commits=state.has_commits)
