import asyncio
import json
import logging
import os
import uuid

from fastapi import WebSocket
from fastapi_startkit import Config
from fastapi_startkit.application import app

from app.actions.agent_startup import wait_for_agent_cli
from app.actions.claude_hook_action import ClaudeHookAction, agent_env
from app.actions.mcp_setting_write_action import sync_global_mcp_config
from app.actions.relay_delivery import deliver_pending_relay_messages
from app.domain.agents.actions.engineering_manager_provision_action import (
    EngineeringManagerProvisionAction,
)
from app.domain.agents.constants.engineering_manager import DEFAULT_ENGINEERING_MANAGER_DIRECTORY
from app.domain.settings.services.terminal_launch_service import TerminalLaunchService
from app.models.Agent import Agent
from app.services.gemini_cli import validate_gemini_cli
from app.services.relay_identity import issue_agent_token
from app.terminal.agent_session import attach_client, live_terminal, own_session, spawn_lock
from app.terminal.claude_monitor import make_claude_session_monitor
from app.terminal.cli_supervisor import supervise_cli
from app.terminal.manager import TerminalManager
from app.terminal.readiness import mark_booting

logger = logging.getLogger(__name__)


def build_engineering_manager_prompt_suffix(agent_id: int, working_directory: str) -> str:
    mcp_url = f"{Config.get('fastapi.app_url').rstrip('/')}/mcp"
    return (
        f"\n\n## Global Engineering Manager Context\n"
        f"- Your agent ID is {agent_id}. Always use this ID as `sender_agent_id` or `actor_agent_id` in MCP calls.\n"
        f"- Your working directory is `{working_directory}`. Store your persistent memories, progress logs, "
        f"and status notes as files here.\n"
        f"- You are connected globally to Keera's MCP server at `{mcp_url}` (not restricted to any single project).\n"
        f"- Use `list_projects` and `get_global_status` to inspect all projects and see which ones are running, "
        f"`list_tasks` and `list_agents` (with or without `project_id`/`project_path`) to inspect work across projects, "
        f"and `send_message_to_agent` to coordinate with project PMs and agents."
    )


async def attach(websocket: WebSocket):
    await websocket.accept()
    agent_record = await EngineeringManagerProvisionAction.prepare().handle()
    raw_dir = (
        getattr(agent_record, "working_directory", None) or DEFAULT_ENGINEERING_MANAGER_DIRECTORY
    )
    cwd = os.path.expanduser(raw_dir)
    try:
        await asyncio.to_thread(os.makedirs, cwd, exist_ok=True)
        await asyncio.to_thread(sync_global_mcp_config, cwd)
        await asyncio.to_thread(ClaudeHookAction.prepare(cwd).execute)
    except OSError:
        logger.exception("Failed to prepare Engineering Manager working directory %s", cwd)
        await websocket.send_text(
            json.dumps(
                {
                    "type": "error",
                    "message": "Unable to prepare Engineering Manager working directory.",
                }
            )
        )
        await websocket.close(code=1011, reason="working directory unavailable")
        return

    async with spawn_lock(agent_record.id):
        agent_record = await Agent.where("id", agent_record.id).where_null("deleted_at").first()
        if not agent_record:
            await websocket.close(code=1008, reason="Engineering Manager not found")
            return
        session_id = agent_record.session_id
        terminal = live_terminal(session_id)
        if terminal is None:
            session_id = await _spawn_session(websocket, agent_record, cwd)
            terminal = live_terminal(session_id)
    if terminal is None:
        return

    await attach_client(websocket, session_id, terminal, cwd)


async def _spawn_session(websocket: WebSocket, agent_record: Agent, cwd: str) -> str | None:
    try:
        await asyncio.to_thread(validate_gemini_cli, agent_record.provider)
    except RuntimeError as exc:
        await websocket.send_text(json.dumps({"type": "error", "message": str(exc)}))
        await websocket.close(code=1011, reason="provider unavailable")
        return None

    session_id = str(uuid.uuid4())
    await Agent.where("id", agent_record.id).update({"session_id": session_id})

    terminal_manager: TerminalManager = app().make("terminal")
    launch = await TerminalLaunchService().resolve_agent_launch(
        agent_env(agent_record.id, None, await issue_agent_token(agent_record.id))
    )
    terminal_manager.create(
        shell=launch.shell,
        args=launch.args,
        cwd=cwd,
        session_id=session_id,
        env=launch.env,
    )
    terminal = terminal_manager.get(session_id)

    ready_event = mark_booting(session_id)
    asyncio.create_task(_signal_ready_and_relay(ready_event, agent_record.id, terminal))

    def build_cmd(agent: Agent) -> str:
        return agent.to_command(
            system_prompt_suffix=build_engineering_manager_prompt_suffix(agent.id, cwd)
        )

    monitor = make_claude_session_monitor(
        agent_id=agent_record.id,
        confirm_output=agent_record.provider != "gemini",
        terminal=terminal,
        terminal_manager=terminal_manager,
        session_id=session_id,
        build_cmd=build_cmd,
    )
    supervisor = supervise_cli(agent_record.id, terminal, session_id, build_cmd)
    own_session(
        agent_record.id,
        session_id,
        terminal,
        on_output=monitor,
        auto_send=supervisor.launch_line(build_cmd(agent_record)).encode() + b"\n",
    )
    return session_id


async def _signal_ready_and_relay(event: asyncio.Event, agent_id: int, terminal) -> None:
    await wait_for_agent_cli(terminal, agent_id)
    event.set()
    await deliver_pending_relay_messages(agent_id)
