import asyncio
import json
import os
from functools import partial
from typing import Annotated

from fastapi import Header, Request
from fastapi.responses import JSONResponse
from fastapi_startkit.application import app

from app.actions.agent_question_action import settle_pending_questions
from app.actions.agent_status_action import (
    CLEARED_ATTENTION,
    hook_agent_id,
    live_agent,
    notify_agent_status,
    push_to_bridge,
    utc_now,
)
from app.actions.relay_delivery import deliver_pending_relay_messages
from app.domain.agents.queues.background_queue import hook_events, relay_deliveries
from app.models.Agent import Agent
from app.models.AgentRelayMessage import AgentRelayMessage
from app.models.Project import Project
from app.terminal.connection_manager import ConnectionManager
from app.terminal.manager import TerminalManager
from app.terminal.readiness import is_cli_ready


def _find_project_bridge(project_cwd: str):
    """Return any active frontend bridge for the given project directory."""
    conn_manager: ConnectionManager = app().make("connections")
    return conn_manager.find_by_cwd(project_cwd)


async def _find_project_by_cwd(cwd: str):
    """Find a project whose path matches cwd, handling ~ vs absolute path differences.
    Also handles worktree paths (e.g. <project>/.claude/worktrees/agent-N)."""
    project = await Project.where("path", cwd).first()
    if project:
        return project
    all_projects = await Project.all()
    # Exact match after ~ expansion
    match = next((p for p in all_projects if os.path.expanduser(p.path) == cwd), None)
    if match:
        return match
    # Worktree path: cwd is <project_path>/.claude/worktrees/agent-N
    worktrees_suffix = os.path.join(".claude", "worktrees") + os.sep
    for p in all_projects:
        expanded = os.path.expanduser(p.path)
        if cwd.startswith(os.path.join(expanded, worktrees_suffix)):
            return p
    return None


async def claude_stopped(
    request: Request, x_keera_agent_id: Annotated[str | None, Header()] = None
):
    """
    Receives the Claude Code Stop hook POST.
    Payload includes: session_id, cwd, hook_event_name, stop_hook_active, etc.
    We use `cwd` to find the active WebSocket and notify the frontend.
    Only the agent the Stop is attributed to (agent-id header, else its worktree cwd)
    moves to waiting.
    """
    try:
        body = await request.json()
    except Exception:
        body = {}

    cwd = body.get("cwd", "")

    if not cwd:
        return JSONResponse({}, status_code=200)

    agent_id = hook_agent_id(x_keera_agent_id, cwd)
    hook_events.dispatch(
        partial(_apply_stop, agent_id, cwd),
        key=agent_id if agent_id is not None else cwd,
        context=f"agent {agent_id} Stop",
    )
    return JSONResponse({}, status_code=200)


async def _apply_stop(agent_id: int | None, cwd: str) -> None:
    if agent_id is not None:
        await settle_pending_questions(agent_id)

    project = await _find_project_by_cwd(cwd)
    if project:
        await Project.where("id", project.id).update({"claude_status": "idle"})
    elif agent_id is None:
        return

    project_cwd = os.path.expanduser(project.path) if project else cwd
    _push_claude_stopped(project_cwd)
    await _mark_stopped_agent_waiting(agent_id)

    relay_deliveries.dispatch(
        partial(_deliver_agent_relay_messages, project, project_cwd)
        if project
        else partial(_deliver_global_agent_relay, agent_id, cwd),
        context=f"after agent {agent_id} Stop",
    )


def _push_claude_stopped(cwd: str) -> None:
    bridge = _find_project_bridge(cwd)
    if bridge:
        push_to_bridge(bridge, json.dumps({"type": "claude_stopped", "cwd": cwd}))


async def _mark_stopped_agent_waiting(agent_id: int | None) -> None:
    # An unattributed Stop comes from some other Claude session in the project (the PM,
    # the user's own terminal, a stale hook config) and does not say which agent
    # stopped; treating it as "every running agent stopped" froze still-working agents.
    if agent_id is None:
        return
    agent = await live_agent(agent_id).where_in("status", ["running", "needs_input"]).first()
    if not agent:
        return
    await live_agent(agent_id).update(
        {
            "status": "waiting",
            "current_activity": None,
            **CLEARED_ATTENTION,
            "updated_at": utc_now(),
        }
    )
    # The Stop hook only pushes `claude_stopped` (no agent_id), so without this the
    # frontend's per-agent question dedupe never clears and the next question stays silent.
    await notify_agent_status(agent, "waiting")


async def _deliver_global_agent_relay(agent_id: int, cwd: str) -> None:
    agent = await live_agent(agent_id).where_not_null("session_id").first()
    if not agent:
        return
    pending = (
        await AgentRelayMessage.where("to_agent_id", agent.id)
        .where("status", "pending")
        .order_by("id", "asc")
        .get()
    )
    if not pending:
        return

    terminal_manager: TerminalManager = app().make("terminal")
    terminal = terminal_manager.find(agent.session_id) if agent.session_id else None
    if not terminal or not is_cli_ready(agent.session_id):
        return

    await asyncio.sleep(1.0)
    delivered = await deliver_pending_relay_messages(agent.id)
    if not delivered:
        return

    _push_relay_delivered(cwd, agent.id, delivered)


async def _deliver_agent_relay_messages(project, cwd: str) -> None:
    """
    After any Claude instance stops, check for pending relay messages
    for all agents in the project and inject them into active PTYs.
    This creates the continuous back-and-forth flow between agents.
    """
    # Only agents with a live session can receive a message; scanning every
    # agent ever created ran hundreds of queries on each Stop hook.
    agents = (
        await Agent.where("project_id", project.id)
        .where_null("deleted_at")
        .where_not_null("session_id")
        .get()
    )
    if not agents:
        return

    for agent in agents:
        pending = (
            await AgentRelayMessage.where("to_agent_id", agent.id)
            .where("status", "pending")
            .order_by("id", "asc")
            .get()
        )
        if not pending:
            continue

        terminal_manager: TerminalManager = app().make("terminal")
        terminal = terminal_manager.find(agent.session_id) if agent.session_id else None
        # A booting agent gets its backlog from the spawn path, after its first task.
        if not terminal or not is_cli_ready(agent.session_id):
            continue

        # Small delay so Claude has time to return to the prompt
        await asyncio.sleep(1.0)

        delivered = await deliver_pending_relay_messages(agent.id)
        if not delivered:
            continue

        _push_relay_delivered(cwd, agent.id, delivered)


def _push_relay_delivered(cwd: str, agent_id: int, count: int) -> None:
    bridge = _find_project_bridge(cwd)
    if bridge:
        push_to_bridge(
            bridge,
            json.dumps({"type": "agent_relay_delivered", "agent_id": agent_id, "count": count}),
        )
