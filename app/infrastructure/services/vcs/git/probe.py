import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class GitProbeResult:
    is_git: bool
    branch: str | None
    remote: str | None


def _run_git(path: str, args: list[str]) -> str | None:
    try:
        result = subprocess.run(
            ["git", "-C", path, *args],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    output = result.stdout.strip()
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


def probe_git_directory(path: str) -> GitProbeResult:
    inside = _run_git(path, ["rev-parse", "--is-inside-work-tree"])
    if inside != "true":
        return GitProbeResult(is_git=False, branch=None, remote=None)
    branch = _run_git(path, ["symbolic-ref", "--short", "HEAD"]) or _run_git(
        path, ["rev-parse", "--abbrev-ref", "HEAD"]
    )
    remote = _format_remote(_run_git(path, ["remote", "get-url", "origin"]))
    return GitProbeResult(is_git=True, branch=branch, remote=remote)
