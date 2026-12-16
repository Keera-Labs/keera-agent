import asyncio
import datetime
import json
import os
import subprocess
import time
import uuid

from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi_startkit.application import app
from fastapi_startkit.logging import Log

from app.actions.agent_startup import wait_for_agent_cli
from app.actions.agent_status_action import CLEARED_ATTENTION, live_agent, notify_agent_status
from app.actions.claude_hook_action import ClaudeHookAction, agent_env
from app.actions.relay_delivery import deliver_pending_relay_messages
from app.actions.terminal_write_action import TerminalWriteAction
from app.infrastructure.services.vcs.git.repository_state import (
    RepositoryNotReady,
    ensure_worktree_base,
)
from app.models.Agent import Agent
from app.models.Project import Project
from app.services.claude_config_dir import agent_config_dir, provider_config_env
from app.services.gemini_cli import validate_gemini_cli
from app.services.relay_identity import issue_agent_token
from app.services.worktree_cleanup import cleanup_agent_worktree
from app.services.worktree_files import copy_worktree_files
from app.terminal.claude_monitor import make_claude_session_monitor
from app.terminal.cli_supervisor import supervise_cli
from app.terminal.connection_manager import ConnectionManager
from app.terminal.manager import TerminalManager
from app.terminal.readiness import claude_ready, mark_booting
from app.terminal.websocket_terminal import WebsocketTerminal

# Minimum lifetime (seconds) for a Claude process to count as a successful session
_MIN_SESSION_LIFETIME = 5.0


def _activity_summary(message: str) -> str:
    """First non-empty line of an injected message, trimmed for the dashboard."""
    for line in (message or "").splitlines():
        stripped = line.strip()
        if stripped:
            return stripped[:140]
    return "Working…"


async def _mark_agent_working(agent: Agent, message: str) -> None:
    """Record that an agent just started actively working — powers the dashboard's
    running state, current-activity text, and elapsed timer."""
    now = datetime.datetime.now().isoformat(sep=" ", timespec="seconds")
    await live_agent(agent.id).update(
        {
            "status": "running",
            "started_at": now,
            "current_activity": _activity_summary(message),
            **CLEARED_ATTENTION,
        }
    )
    # Triggering a running or booting agent bypasses the hook-event path entirely, so
    # without this push the frontend's per-agent question dedupe never clears and a
    # question the agent asks after being re-triggered stays silent.
    await notify_agent_status(agent, "running")


async def _inject_when_ready(session_id: str, message: str, timeout: float = 30.0) -> None:
    """Wait for Claude to signal ready, then inject the message. Falls back after timeout."""
    event = claude_ready.get(session_id)
    if event:
        try:
            await asyncio.wait_for(event.wait(), timeout=timeout)
        except asyncio.TimeoutError:
            pass
    await TerminalWriteAction.prepare(session_id, message).execute()


async def trigger(request: Request, agent_id: int):
    """
    Trigger an agent with an initial message.
    If the agent's PTY is already running (WebSocket terminal open), waits for Claude
    to be ready then injects the message. Otherwise spawns a headless PTY, starts
    Claude interactively, and injects the message once it's ready.
    """
    body = await request.json()
    message = (body.get("message") or "").strip()
    if not message:
        return JSONResponse({"error": "message is required"}, status_code=400)

    agent = await Agent.find_or_fail(agent_id)
    project = await Project.find_or_fail(agent.project_id)

    # If an interactive Claude session is already running, wait for it to be ready then inject
    session_id = agent.session_id
    terminal_manager: TerminalManager = app().make("terminal")
    if session_id and terminal_manager.find(session_id):
        asyncio.create_task(_inject_when_ready(session_id, message))
        await _mark_agent_working(agent, message)
        return JSONResponse({"status": "injected", "message": "Message queued for running agent"})

    try:
        await asyncio.to_thread(validate_gemini_cli, agent.provider)
    except RuntimeError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)

    cwd = os.path.expanduser(project.path)
    try:
        await ensure_agent_worktree_base(agent, cwd)
    except RepositoryNotReady as exc:
        return JSONResponse({"error": exc.message}, status_code=409)

    # No PTY running — spawn a headless terminal and run claude interactively
    asyncio.create_task(_spawn_headless_agent(agent, project, cwd, message))
    return JSONResponse({"status": "starting", "message": "Agent is starting up..."})


async def ensure_agent_worktree_base(agent, cwd: str) -> None:
    if getattr(agent, "use_worktree", True):
        await ensure_worktree_base(cwd)


def prepare_agent_cwd(agent, cwd: str, copy_paths: list[str] | None = None) -> str:
    ClaudeHookAction.prepare(cwd).execute()
    return ensure_agent_worktree(agent, cwd, copy_paths)


def ensure_agent_worktree(agent, cwd: str, copy_paths: list[str] | None = None) -> str:
    if not getattr(agent, "use_worktree", True):
        return cwd
    runs_in_worktree = getattr(agent, "provider", None) in ("codex", "gemini")
    if not runs_in_worktree and not copy_paths:
        return cwd

    if runs_in_worktree:
        worktree_path = _create_agent_worktree(agent, cwd)
        copy_worktree_files(cwd, worktree_path, copy_paths or [])
        return worktree_path
    try:
        worktree_path = _create_agent_worktree(agent, cwd)
    except RuntimeError as exc:
        Log.warning(f"Agent {agent.id} worktree not pre-created, files not copied: {exc}")
        return cwd
    copy_worktree_files(cwd, worktree_path, copy_paths)
    return cwd


def _create_agent_worktree(agent, cwd: str) -> str:
    worktree_name = f"agent-{agent.id}"
    worktree_path = os.path.join(cwd, ".claude", "worktrees", worktree_name)
    branch_name = f"worktree-{worktree_name}"
    subprocess.run(["git", "worktree", "prune"], capture_output=True, cwd=cwd)
    registered = _registered_worktree_paths(cwd)
    if os.path.realpath(worktree_path) in registered and os.path.isdir(worktree_path):
        return worktree_path
    existing_path = discover_worktree_path(cwd, branch_name)
    if existing_path:
        return existing_path
    _set_aside_unregistered_directory(worktree_path)

    branch = subprocess.run(
        ["git", "branch", "--list", branch_name],
        capture_output=True,
        text=True,
        cwd=cwd,
    )
    command = ["git", "worktree", "add"]
    if not branch.stdout.strip():
        command.extend(("-b", branch_name))
        command.append(worktree_path)
    else:
        command.extend((worktree_path, branch_name))
    result = subprocess.run(command, capture_output=True, text=True, cwd=cwd)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "Failed to create agent worktree")
    return worktree_path


def _registered_worktree_paths(cwd: str) -> set[str]:
    result = subprocess.run(
        ["git", "worktree", "list", "--porcelain"],
        capture_output=True,
        text=True,
        cwd=cwd,
    )
    if result.returncode != 0:
        return set()
    return {
        os.path.realpath(line[len("worktree ") :].strip())
        for line in result.stdout.splitlines()
        if line.startswith("worktree ")
    }


def _set_aside_unregistered_directory(path: str) -> None:
    if not os.path.lexists(path):
        return
    if os.path.isdir(path) and not os.listdir(path):
        os.rmdir(path)
        return
    os.rename(path, f"{path}.stale-{uuid.uuid4().hex}")


def discover_worktree_path(cwd: str, branch_name: str) -> str | None:
    """Return the real filesystem path of the worktree checked out on ``branch_name``.

    Parses ``git worktree list --porcelain`` instead of reconstructing the path from a
    convention, so an agent worktree registered at a non-default location is
    still found. Returns None when no worktree has that branch checked out.
    """
    result = subprocess.run(
        ["git", "worktree", "list", "--porcelain"],
        capture_output=True,
        text=True,
        cwd=cwd,
    )
    if result.returncode != 0:
        return None

    current_path: str | None = None
    for line in result.stdout.splitlines():
        if line.startswith("worktree "):
            current_path = line[len("worktree ") :].strip()
        elif line.startswith("branch "):
            ref = line[len("branch ") :].strip()
            if ref == f"refs/heads/{branch_name}" or ref == branch_name:
                return current_path
    return None


def discover_agent_worktree(cwd: str, agent_id: int) -> tuple[str, str] | None:
    """Return ``(path, branch)`` for the agent's worktree, keyed on its path.

    An agent's worktree lives at ``<cwd>/.claude/worktrees/agent-{id}``. Its
    branch is not necessarily ``worktree-agent-{id}`` — the agent may have
    committed its work on a differently named branch (e.g. ``task/1310-...``).
    We therefore locate the worktree by its stable path and report the branch
    git actually has checked out there, so callers adopt the real work instead
    of a synthetic default name. Returns None when no such worktree exists, or
    when it is in a detached-HEAD state (no branch to adopt).
    """
    result = subprocess.run(
        ["git", "worktree", "list", "--porcelain"],
        capture_output=True,
        text=True,
        cwd=cwd,
    )
    if result.returncode != 0:
        return None

    target = os.path.realpath(os.path.join(cwd, ".claude", "worktrees", f"agent-{agent_id}"))
    current_path: str | None = None
    for line in result.stdout.splitlines():
        if line.startswith("worktree "):
            current_path = line[len("worktree ") :].strip()
        elif line.startswith("branch ") and current_path is not None:
            if os.path.realpath(current_path) == target:
                ref = line[len("branch ") :].strip()
                branch = ref[len("refs/heads/") :] if ref.startswith("refs/heads/") else ref
                return current_path, branch
    return None


def _build_relay_instructions(agent, cwd: str, base_url: str, siblings) -> str:
    """Build the relay-instructions system-prompt suffix for an agent."""
    if siblings:
        agent_roster = "\n".join(f"  - {a.name} (ID: {a.id})" for a in siblings)
        roster_section = f"\nAgents you can message:\n{agent_roster}\n"
    else:
        roster_section = "\nNo other agents are currently registered in this project.\n"

    return (
        f"\n\n---\n"
        f"AGENT COMMUNICATION PROTOCOL\n"
        f"Your agent ID is: {agent.id}\n"
        f"Project ID: {agent.project_id}\n"
        f"Project directory: {cwd}\n"
        f"{roster_section}"
        f"To send a message to another agent, use the MCP tool send_message_to_agent or run:\n"
        f"  curl -s -X POST {base_url}/mcp \\\n"
        f"    -H 'Content-Type: application/json' \\\n"
        f'    -d \'{{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{{"name":"send_message_to_agent","arguments":{{"sender_agent_id":{agent.id},"receiver_agent_id":TARGET_ID,"message":"your message"}}}}}}\'\n'
        f"Messages you receive appear as: [Message from Agent '<name>']: <content>\n"
        f"To create and start a NEW agent use the MCP tool spawn_agent."
    )


def first_message(relay_instructions: str, initial_message: str) -> str:
    return f"{relay_instructions.strip()}\n\n{initial_message}"


def _make_after_restart(terminal, message: str):
    """Return an async callable that re-injects the first message after a Claude restart."""

    async def _after_restart():
        await terminal.send(message)

    return _after_restart


async def _is_deleted(agent_id: int) -> bool:
    return not await Agent.where("id", agent_id).where_null("deleted_at").first()


async def _spawn_headless_agent(agent, project, cwd: str, initial_message: str) -> None:
    """Spawn a Terminal for the agent without a WebSocket — triggered from the backend.

    Parts 1 & 3 are handled by make_claude_session_monitor via WebsocketTerminal(ws=None).
    Part 2 – Reset has_session=False if the process exits in < _MIN_SESSION_LIFETIME seconds.
    """
    if await _is_deleted(agent.id):
        return

    try:
        await asyncio.to_thread(validate_gemini_cli, agent.provider)
    except RuntimeError as exc:
        if await live_agent(agent.id).update(
            {
                "status": "needs_input",
                "attention_kind": "permission",
                "attention_prompt": str(exc),
                "current_activity": str(exc),
            }
        ):
            await notify_agent_status(agent, "needs_input", "permission")
        return

    try:
        await ensure_agent_worktree_base(agent, cwd)
    except RepositoryNotReady as exc:
        if await live_agent(agent.id).update(
            {
                "status": "needs_input",
                "attention_kind": "permission",
                "attention_prompt": exc.message,
                "current_activity": exc.message,
            }
        ):
            await notify_agent_status(agent, "needs_input", "permission")
        return

    base_url = app().make("config").get("fastapi.app_url")

    if getattr(agent, "provider", None) not in ("codex", "gemini") and getattr(
        agent, "use_worktree", True
    ):
        # A leftover worktree/branch blocks `claude --worktree`; one holding
        # unsaved work is kept, and the CLI reuses it.
        await asyncio.to_thread(cleanup_agent_worktree, cwd, agent.id, 0)
    agent_cwd = await asyncio.to_thread(prepare_agent_cwd, agent, cwd, project.worktree_copy_paths)

    terminal_manager: TerminalManager = app().make("terminal")
    config_dir = await agent_config_dir(agent, project)
    from app.domain.settings.services.terminal_launch_service import TerminalLaunchService

    extra_env = await provider_config_env(agent, project, resolved_claude_dir=config_dir)
    launch = await TerminalLaunchService().resolve_agent_launch(
        agent_env(
            agent.id,
            config_dir,
            await issue_agent_token(agent.id),
            extra_env=extra_env,
        )
    )

    session_id = str(uuid.uuid4())
    # Registered before the session becomes visible (DB row, terminal), so a
    # relay message sent meanwhile is queued instead of typed into the shell.
    ready_event = mark_booting(session_id)
    if not await live_agent(agent.id).update({"session_id": session_id}):
        claude_ready.pop(session_id, None)
        return
    terminal_manager.create(
        shell=launch.shell,
        args=launch.args,
        cwd=agent_cwd,
        session_id=session_id,
        env=launch.env,
    )
    terminal = terminal_manager.get(session_id)
    await _mark_agent_working(agent, initial_message)

    # Give the shell time to start, then launch claude
    await asyncio.sleep(0.5)

    siblings = (
        await Agent.where("project_id", agent.project_id)
        .where("id", "!=", agent.id)
        .where_null("deleted_at")
        .get()
    )

    relay_instructions = _build_relay_instructions(agent, agent_cwd, base_url, siblings)
    # relay_instructions (agent identity, roster, project dir, communication
    # protocol) is prepended to the first user message so the agent has its
    # full context before acting on the task. Sending both as one submission
    # keeps them in a single turn instead of racing two Enters at a booting CLI.
    message = first_message(relay_instructions, initial_message)

    # Re-fetch agent so to_command() uses the current has_session value from DB
    fresh_agent = await Agent.find(agent.id)
    # Deleted while booting: the delete may have looked up session_id before this
    # spawn stored it, so the terminal is ours to tear down.
    if not fresh_agent or getattr(fresh_agent, "deleted_at", None):
        claude_ready.pop(session_id, None)
        await terminal_manager.close(session_id)
        return

    def _build_cmd_with_identity(a):
        """Build claude command with agent identity injected into system prompt."""
        suffix = (
            f"\n\n## Your identity\nYour agent ID is {a.id}. "
            f"When other agents ask you to report back, always use this ID as `sender_agent_id` in send_message_to_agent calls."
        )
        return a.to_command(system_prompt_suffix=suffix)

    # Parts 1 & 3: monitor PTY output via WebsocketTerminal (no WS connection)
    # after_restart re-injects the initial message so the agent has a task after recovery
    monitor = make_claude_session_monitor(
        agent_id=agent.id,
        confirm_output=agent.provider != "gemini",
        terminal=terminal,
        terminal_manager=terminal_manager,
        session_id=session_id,
        build_cmd=_build_cmd_with_identity,
        after_restart=_make_after_restart(terminal, message),
    )
    bridge = WebsocketTerminal(None, terminal, on_output=monitor)
    supervisor = supervise_cli(agent.id, terminal, session_id, _build_cmd_with_identity)
    asyncio.create_task(
        bridge.run(
            auto_send=supervisor.launch_line(_build_cmd_with_identity(fresh_agent)).encode(),
            stop_on_disconnect=False,
        )
    )

    start_time = time.monotonic()

    # Messages sent while booting stay pending until ready_event is set, so the
    # task always lands first and that backlog is flushed right after it. If
    # the monitor restarted the CLI meanwhile, it registered a new event and
    # its restart path delivers the first message instead.
    await wait_for_agent_cli(terminal, agent.id)
    if claude_ready.get(session_id) is ready_event:
        await terminal.send(message)
        ready_event.set()
        await deliver_pending_relay_messages(agent.id)

    # Notify the frontend if it's already connected
    conn_manager: ConnectionManager = app().make("connections")
    ws_bridge = conn_manager.find_by_cwd(cwd)
    if ws_bridge:
        try:
            await ws_bridge.write(
                json.dumps(
                    {
                        "type": "agent_triggered",
                        "agent_id": agent.id,
                        "message": initial_message,
                    }
                )
            )
        except Exception:
            pass

    # Wait for the process to exit
    while terminal.is_alive():
        await asyncio.sleep(1.0)

    elapsed = time.monotonic() - start_time

    await terminal_manager.close(session_id)
    claude_ready.pop(session_id, None)

    # Part 2: Reset has_session if process exited too quickly — it never established a real session
    if elapsed < _MIN_SESSION_LIFETIME:
        await Agent.where("id", agent.id).update({"has_session": False, "session_id": None})
    else:
        await Agent.where("id", agent.id).update({"session_id": None})
