import asyncio
import os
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
    utc_now,
)
from app.actions.relay_delivery import deliver_pending_relay_messages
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

    stopped_agent_id = hook_agent_id(x_keera_agent_id, cwd)
    if stopped_agent_id is not None:
        await settle_pending_questions(stopped_agent_id)

    project = await _find_project_by_cwd(cwd)
    if project:
        await Project.where("id", project.id).update({"claude_status": "idle"})

    project_cwd = os.path.expanduser(project.path) if project else cwd

    if project:
        asyncio.create_task(_handle_claude_stopped(project, project_cwd, stopped_agent_id))
    elif stopped_agent_id is not None:
        asyncio.create_task(_handle_global_agent_stopped(stopped_agent_id, cwd))

    return JSONResponse({}, status_code=200)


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


async def _notify_stopped(cwd: str, agent_id: int | None) -> None:
    await ConnectionManager.push_json(
        app().make("connections"), cwd, {"type": "claude_stopped", "cwd": cwd}
    )
    await _mark_stopped_agent_waiting(agent_id)


async def _deliver_relay_for_agents(agents: list[Agent], cwd: str) -> None:
    if not agents:
        return
    terminal_manager: TerminalManager = app().make("terminal")
    conn_manager: ConnectionManager = app().make("connections")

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

        await ConnectionManager.push_json(
            conn_manager,
            cwd,
            {
                "type": "agent_relay_delivered",
                "agent_id": agent.id,
                "count": delivered,
            },
        )


async def _handle_global_agent_stopped(agent_id: int, cwd: str) -> None:
    await _notify_stopped(cwd, agent_id)
    agent = await live_agent(agent_id).where_not_null("session_id").first()
    if agent:
        await _deliver_relay_for_agents([agent], cwd)


async def _handle_claude_stopped(project, project_cwd: str, agent_id: int | None = None) -> None:
    await _notify_stopped(project_cwd, agent_id)
    await _deliver_agent_relay_messages(project, project_cwd)


async def _deliver_agent_relay_messages(project, cwd: str) -> None:
    agents = (
        await Agent.where("project_id", project.id)
        .where_null("deleted_at")
        .where_not_null("session_id")
        .get()
    )
    await _deliver_relay_for_agents(agents, cwd)
