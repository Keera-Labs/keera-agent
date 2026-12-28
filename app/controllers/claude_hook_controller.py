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
from app.domain.projects.repositories.project_repository import ProjectRepository
from app.models.Agent import Agent
from app.models.AgentRelayMessage import AgentRelayMessage
from app.models.Project import Project
from app.terminal.connection_manager import ConnectionManager
from app.terminal.manager import TerminalManager
from app.terminal.readiness import is_cli_ready


async def _find_project_by_cwd(cwd: str):
    return await ProjectRepository().find_by_cwd(cwd)


async def claude_stopped(
    request: Request, x_keera_agent_id: Annotated[str | None, Header()] = None
):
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
    _push_to_cwd(project_cwd, {"type": "claude_stopped", "cwd": project_cwd})
    await _mark_stopped_agent_waiting(agent_id)

    relay_deliveries.dispatch(
        partial(_deliver_agent_relay_messages, project, project_cwd)
        if project
        else partial(_deliver_global_agent_relay, agent_id, cwd),
        context=f"after agent {agent_id} Stop",
    )


def _push_to_cwd(cwd: str, payload: dict) -> None:
    conn_manager: ConnectionManager = app().make("connections")
    bridge = conn_manager.find_by_cwd(cwd)
    if bridge:
        push_to_bridge(bridge, json.dumps(payload))


async def _mark_stopped_agent_waiting(agent_id: int | None) -> None:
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
    await notify_agent_status(agent, "waiting")


async def _deliver_relay_for_agents(agents: list[Agent], cwd: str) -> None:
    if not agents:
        return
    terminal_manager: TerminalManager = app().make("terminal")

    for agent in agents:
        pending = (
            await AgentRelayMessage.where("to_agent_id", agent.id)
            .where("status", "pending")
            .order_by("id", "asc")
            .get()
        )
        if not pending:
            continue

        terminal = terminal_manager.find(agent.session_id) if agent.session_id else None
        if not terminal or not is_cli_ready(agent.session_id):
            continue

        await asyncio.sleep(1.0)

        delivered = await deliver_pending_relay_messages(agent.id)
        if not delivered:
            continue

        _push_to_cwd(
            cwd,
            {"type": "agent_relay_delivered", "agent_id": agent.id, "count": delivered},
        )


async def _deliver_global_agent_relay(agent_id: int, cwd: str) -> None:
    agent = await live_agent(agent_id).where_not_null("session_id").first()
    if agent:
        await _deliver_relay_for_agents([agent], cwd)


async def _deliver_agent_relay_messages(project, cwd: str) -> None:
    agents = (
        await Agent.where("project_id", project.id)
        .where_null("deleted_at")
        .where_not_null("session_id")
        .get()
    )
    await _deliver_relay_for_agents(agents, cwd)
