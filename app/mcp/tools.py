"""MCP tool definitions — Tool subclasses for all 11 Keera tools."""

import json
import os
from typing import Literal, Optional, Union

from fastapi_startkit.mcp import Response, Tool
from pydantic import BaseModel, Field

from app.actions.agent_health_action import (
    agent_health,
    has_live_session,
    heartbeat_age,
    record_heartbeat,
)
from app.actions.command_run_start_action import start_command_run
from app.application.mcp.tools.task_tools import TASK_TOOLS
from app.constant.agent_types import DEFAULT_AGENT_TYPE, AgentType
from app.domain.projects.repositories.project_repository import ProjectRepository
from app.domain.tasks.services.task_policy import TaskRules, task_actor
from app.models.Command import Command
from app.models.Project import Project
from app.services.command_workspace import CommandWorkspace
from app.services.process import CommandError

# ── send_message_to_agent ─────────────────────────────────────────────────────


class SendMessageInput(BaseModel):
    sender_agent_id: int = Field(description="Your own agent ID (numeric).")
    receiver_agent_id: Union[int, str] = Field(
        description="The ID (numeric) or name of the agent to send the message to."
    )
    message: str = Field(description="The message content to send.")


class SendMessageTool(Tool):
    name = "send_message_to_agent"
    description = (
        "Send a message from this agent to another agent. "
        "receiver_agent_id accepts either a numeric agent ID or the agent's name. "
        "If the target agent is active, the message is delivered immediately to its terminal. "
        "Otherwise it is queued and delivered when it next connects."
    )

    def schema(self):
        return SendMessageInput

    async def handle(self, arguments: dict) -> Response:
        from app.actions.agent_message_send_action import AgentMessageSendAction
        from app.models.Agent import Agent

        # Validate required fields explicitly so callers get a clear error message
        missing = [
            f
            for f in ("sender_agent_id", "receiver_agent_id", "message")
            if f not in arguments or arguments[f] is None
        ]
        if missing:
            return Response.text(
                f"Error: missing required parameter(s): {', '.join(missing)}. "
                "Expected: sender_agent_id (int), receiver_agent_id (int or agent name), message (str)."
            )

        sender_id = arguments["sender_agent_id"]
        if not isinstance(sender_id, int):
            try:
                sender_id = int(sender_id)
            except (TypeError, ValueError):
                return Response.text(
                    f"Error: sender_agent_id must be a numeric agent ID, got '{sender_id}'. "
                    "Expected: sender_agent_id (int), receiver_agent_id (int or agent name), message (str)."
                )

        sender = await Agent.find(sender_id)
        if not sender:
            return Response.text(f"Error: agent #{sender_id} not found")
        if getattr(sender, "deleted_at", None):
            return Response.text(f"Error: agent #{sender_id} not found or has been deleted")

        # receiver_agent_id accepts int ID or string name
        raw_receiver = arguments["receiver_agent_id"]
        receiver = None
        if isinstance(raw_receiver, int) or (
            isinstance(raw_receiver, str) and raw_receiver.isdigit()
        ):
            receiver = await Agent.find(int(raw_receiver))
            if not receiver:
                return Response.text(f"Error: agent #{raw_receiver} not found")
            if getattr(receiver, "deleted_at", None):
                return Response.text(f"Error: agent #{raw_receiver} not found or has been deleted")
        else:
            # Look up by name (case-insensitive), skip deleted agents
            all_agents = await Agent.where_null("deleted_at").get()
            name_lower = str(raw_receiver).lower()
            for a in all_agents:
                if (a.name or "").lower() == name_lower:
                    receiver = a
                    break
            if not receiver:
                return Response.text(
                    f"Error: no agent found with name '{raw_receiver}'. "
                    "Use list_agents to see available agents and their IDs."
                )

        content = str(arguments["message"]).strip()
        if not content:
            return Response.text("Error: message cannot be empty")

        msg_id, delivered = await AgentMessageSendAction.prepare(
            sender, receiver, content
        ).execute()

        if delivered:
            return Response.text(f"Message delivered to agent '{receiver.name}' (#{msg_id})")
        return Response.text(
            f"Message queued for agent '{receiver.name}' (#{msg_id}) — will be delivered when Claude is ready"
        )


# ── get_agent_messages ────────────────────────────────────────────────────────


class GetAgentMessagesInput(BaseModel):
    project_path: str = Field(
        description="Absolute path of the project (use current working directory)."
    )
    unread_only: bool = Field(
        default=False, description="If true, return only unread/pending messages."
    )


class GetAgentMessagesTool(Tool):
    name = "get_agent_messages"
    description = "Get messages in the inbox for this agent (sent from other agents)."

    def schema(self):
        return GetAgentMessagesInput

    async def handle(self, arguments: dict) -> Response:
        from app.models.AgentMessage import AgentMessage

        project = await ProjectRepository().find_by_path(arguments["project_path"])
        if not project:
            return Response.text(
                f"Error: no Keera project found at path '{arguments['project_path']}'"
            )

        q = AgentMessage.where("receiver_project_id", project.id)
        if arguments.get("unread_only"):
            q = q.where("status", "pending")
        messages = await q.order_by("id", "asc").get()

        if not messages:
            return Response.text("No messages.")

        projects = await Project.all()
        proj_map = {p.id: p for p in projects}

        lines = []
        for m in messages:
            sender_name = (
                proj_map[m.sender_project_id].name
                if m.sender_project_id in proj_map
                else str(m.sender_project_id)
            )
            lines.append(f"[#{m.id}] [{m.status}] From {sender_name}: {m.content}")
        return Response.text("\n".join(lines))


# ── list_agents ───────────────────────────────────────────────────────────────


class ListAgentsInput(BaseModel):
    project_path: str = Field(
        description="Absolute path of the project (use the current working directory)."
    )


class ListAgentsTool(Tool):
    name = "list_agents"
    description = "List all agents registered in the current project."

    def schema(self):
        return ListAgentsInput

    async def handle(self, arguments: dict) -> Response:
        from app.models.Agent import Agent

        project = await ProjectRepository().find_by_path(arguments["project_path"])
        if not project:
            return Response.text(
                f"Error: no Keera project found at path '{arguments['project_path']}'"
            )

        agents = await Agent.where("project_id", project.id).where_null("deleted_at").get()
        if not agents:
            return Response.text("No agents registered in this project.")

        lines = [f"Agents in '{project.name}' (project_id={project.id}):"]
        for a in agents:
            health = agent_health(a, has_live_session(a))
            note = f", note: {a.heartbeat_note}" if a.heartbeat_note else ""
            lines.append(
                f"  - {a.name} (ID: {a.id}, type: {a.agent_type}, provider: {a.provider}, "
                f"status: {a.status}, health: {health}, last heartbeat: {heartbeat_age(a)}{note})"
            )
        return Response.text("\n".join(lines))


# ── spawn_agent ───────────────────────────────────────────────────────────────


class SpawnAgentInput(BaseModel):
    project_path: str = Field(
        description="Absolute path of the project (use the current working directory)."
    )
    name: str = Field(
        description="Short display name for the agent (e.g. 'Backend Engineer', 'QA Bot')."
    )
    agent_type: str = Field(
        pattern=AgentType.pattern(),
        description="Role type for the agent.",
    )
    message: Optional[str] = Field(
        default=None,
        description="Initial task or instruction to send to the agent after it starts. Omit to create an idle agent.",
    )
    provider: Optional[Literal["codex", "claude", "gemini"]] = Field(
        default=None,
        description=(
            "Agent backend to run (codex, claude or gemini). Omit to follow the provider "
            "distribution setting (default provider or evenly distributed)."
        ),
    )
    complexity: str = Field(
        pattern="^(easy|medium|hard)$",
        description=(
            "Task complexity (easy|medium|hard). REQUIRED — it selects the model "
            "configured for that tier in Settings > Providers; without a saved choice "
            "codex uses gpt-5.6-luna/gpt-5.6-terra/gpt-5.6-sol and claude uses "
            "claude-sonnet-5/claude-opus-5/claude-fable-5; gemini uses gemini-3.8-flash for all tiers."
        ),
    )
    task_id: Optional[int] = Field(
        default=None, description="ID of the task this agent is working on."
    )
    from_agent_id: Optional[int] = Field(
        default=None,
        description="ID of the agent spawning this one. Sets orchestrator_id on the new agent.",
    )


class SpawnAgentTool(Tool):
    name = "spawn_agent"
    description = (
        "Create a new agent in the current project and optionally start it with an initial task. "
        "The new agent will appear in the sidebar immediately. "
        f"Use this to delegate work to specialist agents ({', '.join(t.value for t in AgentType)}). "
        "An omitted provider follows the provider distribution setting in Settings > Providers: "
        "the configured default provider, or, when distributing evenly, the enabled provider with the "
        "fewest active agents; an explicit provider always wins. Complexity selects the model configured for that "
        "tier in Settings > Providers, defaulting to "
        "gpt-5.6-luna/gpt-5.6-terra/gpt-5.6-sol for codex "
        "and claude-sonnet-5/claude-opus-5/claude-fable-5 for claude; gemini-3.8-flash for all gemini tiers."
    )

    def schema(self):
        return SpawnAgentInput

    async def handle(self, arguments: dict) -> Response:
        import asyncio

        from fastapi_startkit.application import app as _app

        from app.actions.agent_create_action import AgentCreateAction
        from app.controllers.global_settings_controller import read_global_settings
        from app.models.Agent import Agent as _Agent
        from app.requests.agent_requests import AgentStoreRequest
        from app.terminal.connection_manager import ConnectionManager

        name = (arguments.get("name") or "").strip()
        if not name:
            return Response.text("Error: name is required")

        # A spawned agent must always belong to the same project as the
        # orchestrator that spawned it. When from_agent_id is supplied the project
        # is derived from the orchestrator and the caller-supplied project_path is
        # ignored — a caller must not be able to place a spawned agent in another
        # project. We fall back to project_path only when there is no orchestrator
        # (e.g. the non-MCP creation paths).
        from_agent_id = arguments.get("from_agent_id")
        orchestrator = None
        if from_agent_id is not None:
            orchestrator = await _Agent.where("id", from_agent_id).where_null("deleted_at").first()
            if not orchestrator:
                return Response.text(f"Error: orchestrator agent #{from_agent_id} not found")

        if orchestrator is not None:
            project = await Project.find(orchestrator.project_id)
            if not project:
                return Response.text(
                    f"Error: orchestrator agent #{from_agent_id} is not attached to a valid project"
                )
        else:
            project = await ProjectRepository().find_by_path(arguments["project_path"])
            if not project:
                return Response.text(
                    f"Error: no Keera project found at path '{arguments['project_path']}'"
                )

        # Enforce per-project agent limit before creating
        settings = await read_global_settings()
        limit = int(settings.get("max_agents_per_project", 10))
        count = await _Agent.where("project_id", project.id).where_null("deleted_at").count()
        if count >= limit:
            return Response.text(
                f"Error: agent limit ({limit}) reached for project '{project.name}'. Delete an agent first."
            )

        # Build the request outside the try so a validation error (e.g. a missing
        # or invalid complexity) surfaces instead of being swallowed as an
        # "Error:" string — only the limit ValueError from execute() is caught.
        complexity = arguments.get("complexity")
        provider = arguments.get("provider")
        if provider is not None:
            from app.ai import providers

            try:
                providers.get(provider)
            except ValueError as exc:
                return Response.text(f"Error: {exc}")
        request_data = {
            "name": name,
            "agent_type": arguments.get("agent_type", DEFAULT_AGENT_TYPE.value),
            "complexity": complexity,
            "description": f"{name} agent",
            # system_prompt is intentionally not forwarded: spawned agents
            # always use their role-based default prompt and a caller must
            # not be able to override an agent's role at spawn time.
            "system_prompt": None,
            "task_id": arguments.get("task_id"),
            "orchestrator_id": arguments.get("from_agent_id"),
        }
        if provider is not None:
            request_data["provider"] = provider
        request = AgentStoreRequest(**request_data)
        try:
            await AgentCreateAction.resolve_provider(project.id, request, settings)
        except ValueError as e:
            return Response.text(f"Error: {e}")
        if arguments.get("message"):
            from app.services.gemini_cli import validate_gemini_cli

            try:
                await asyncio.to_thread(validate_gemini_cli, request.provider)
            except RuntimeError as exc:
                return Response.text(f"Error: {exc}")
        try:
            agent = await AgentCreateAction(project_id=project.id, request=request).execute()
        except ValueError as e:
            return Response.text(f"Error: {e}")

        cwd = os.path.expanduser(project.path)

        payload = json.dumps(
            {
                "type": "agent_created",
                "agent": {
                    "id": agent.id,
                    "project_id": agent.project_id,
                    "name": agent.name,
                    "description": agent.description,
                    "provider": agent.provider,
                    "model": agent.model,
                    "system_prompt": agent.system_prompt,
                    "agent_type": agent.agent_type,
                    "status": agent.status,
                    "task_id": getattr(agent, "task_id", None),
                    "created_at": str(agent.created_at) if agent.created_at else None,
                },
            }
        )
        conn_manager: ConnectionManager = _app().make("connections")
        for bridge in conn_manager.all_for_cwd(cwd):
            try:
                await bridge.write(payload)
            except Exception:
                pass

        message = (arguments.get("message") or "").strip()
        if message:
            from app.controllers.agent_trigger_controller import _spawn_headless_agent

            asyncio.create_task(_spawn_headless_agent(agent, project, cwd, message))
            return Response.text(
                f"Agent '{name}' created (ID: {agent.id}) and starting with task: {message}"
            )

        return Response.text(
            f"Agent '{name}' created (ID: {agent.id}). Use send_message_to_agent to send it a task."
        )


# ── get_orchestrated_agents ───────────────────────────────────────────────────


class GetOrchestratedAgentsInput(BaseModel):
    agent_id: int = Field(description="Your own agent ID.")


class GetOrchestratedAgentsTool(Tool):
    name = "get_orchestrated_agents"
    description = (
        "Return all agents that you have orchestrated (spawned). "
        "Shows their current status so you can track progress across your sub-agents."
    )

    def schema(self):
        return GetOrchestratedAgentsInput

    async def handle(self, arguments: dict) -> Response:
        from app.models.Agent import Agent

        orchestrator_id = arguments.get("agent_id")
        if not orchestrator_id:
            return Response.text("Error: agent_id is required")

        agents = (
            await Agent.where("orchestrator_id", orchestrator_id)
            .where_null("deleted_at")
            .order_by("id", "asc")
            .get()
        )

        if not agents:
            return Response.text("You have not orchestrated any agents yet.")

        rows = []
        for a in agents:
            rows.append(
                {
                    "id": a.id,
                    "name": a.name,
                    "agent_type": a.agent_type,
                    "status": getattr(a, "status", "unknown"),
                    "active": bool(getattr(a, "session_id", None)),
                    "health": agent_health(a, has_live_session(a)).value,
                    "last_heartbeat_at": str(a.last_heartbeat_at) if a.last_heartbeat_at else None,
                    "heartbeat_note": a.heartbeat_note,
                    "worktree_branch": a.worktree_branch,
                    "worktree_head_sha": a.worktree_head_sha,
                    "worktree_last_change_at": str(a.worktree_last_change_at)
                    if a.worktree_last_change_at
                    else None,
                }
            )

        total = len(rows)
        active = sum(1 for r in rows if r["active"])
        summary = f"Orchestrated agents: {total} total, {active} active\n\n"
        return Response.text(summary + json.dumps(rows, indent=2))


# ── delete_agent ──────────────────────────────────────────────────────────────


class DeleteAgentInput(BaseModel):
    agent_id: int = Field(description="ID of the agent to delete.")
    reason: Optional[str] = Field(
        default=None, description="Why the agent is being deleted; reported to its orchestrator."
    )


class DeleteAgentTool(Tool):
    name = "delete_agent"
    description = (
        "Soft-delete an agent by ID. "
        "The agent is marked as deleted (deleted_at is set) and will no longer appear in agent lists. "
        "Its task, if not yet in review, goes back to created, unassigned, and its orchestrator (else the "
        "project's PM) is told. Use this to remove agents that are no longer needed."
    )

    def schema(self):
        return DeleteAgentInput

    async def handle(self, arguments: dict) -> Response:
        import asyncio

        from app.actions.agent_delete_action import AgentDeleteAction, teardown_finished
        from app.models.Agent import Agent
        from app.services.worktree_cleanup import cleanup_agent_worktree

        agent_id = arguments.get("agent_id")
        if not agent_id:
            return Response.text("Error: agent_id is required")

        agent = await Agent.find(agent_id)
        if not agent:
            return Response.text(f"Error: no agent found with ID {agent_id}")

        if getattr(agent, "deleted_at", None) and teardown_finished(agent):
            return Response.text(f"Error: agent {agent_id} has already been deleted")

        if not await AgentDeleteAction(agent, arguments.get("reason")).execute():
            return Response.text(
                f"Error: agent {agent_id} is deleted but another delete is still finishing its "
                "teardown; retry delete_agent shortly"
            )

        text = f"Agent '{agent.name}' (ID: {agent_id}) has been deleted."
        project = await Project.find(agent.project_id)
        if project:
            results = await asyncio.to_thread(
                cleanup_agent_worktree, os.path.expanduser(project.path), agent.id
            )
            kept = [r["error"] for r in results if r["error"]]
            if kept:
                text += " Worktree kept: " + "; ".join(kept)
        return Response.text(text)


# ── heartbeat ─────────────────────────────────────────────────────────────────


class HeartbeatInput(BaseModel):
    agent_id: int = Field(description="Your own agent ID.")
    note: Optional[str] = Field(
        default=None,
        description="Short status, e.g. 'running tests' or 'waiting on review' (max 140 chars).",
    )


class HeartbeatTool(Tool):
    name = "heartbeat"
    description = (
        "Tell the relay you are alive during long silent work (call every 30-60 s). "
        "The optional note is shown to your orchestrator in list_agents."
    )

    def schema(self):
        return HeartbeatInput

    async def handle(self, arguments: dict) -> Response:
        from app.models.Agent import Agent

        agent = await Agent.where("id", arguments.get("agent_id")).where_null("deleted_at").first()
        if not agent:
            return Response.text(f"Error: agent #{arguments.get('agent_id')} not found")
        await record_heartbeat(agent.id, arguments.get("note"))
        return Response.text(f"Heartbeat recorded for agent '{agent.name}'.")


# ── list_commands ─────────────────────────────────────────────────────────────


class ListCommandsInput(BaseModel):
    project_path: str = Field(
        description="Absolute path of the project (use the current working directory)."
    )


class ListCommandsTool(Tool):
    name = "list_commands"
    description = (
        "List the saved commands of the current Keera project as JSON objects with id, "
        "name and command. Start one with run_command."
    )

    def schema(self):
        return ListCommandsInput

    async def handle(self, arguments: dict) -> Response:
        project = await ProjectRepository().find_by_path(arguments["project_path"])
        if not project:
            return Response.text(
                f"Error: no Keera project found at path '{arguments['project_path']}'"
            )

        commands = await Command.where("project_id", project.id).order_by("id").get()
        rows = [
            {"id": command.id, "name": command.label, "command": command.command}
            for command in commands
        ]
        return Response.text(json.dumps(rows, indent=2))


# ── run_command ───────────────────────────────────────────────────────────────


class RunCommandInput(BaseModel):
    project_path: str = Field(
        description="Absolute path of the project (use the current working directory)."
    )
    command: Union[int, str] = Field(
        description="The id (numeric) or name of a command returned by list_commands."
    )
    actor_agent_id: Optional[int] = Field(
        default=None,
        description=(
            "Your own agent ID. Optional when your MCP client sends an agent token. "
            "The command runs in this agent's worktree."
        ),
    )


async def _project_command(project: Project, reference: Union[int, str]) -> Command | None:
    text = str(reference).strip()
    if text.isdigit():
        by_id = await Command.where("project_id", project.id).where("id", int(text)).first()
        if by_id is not None:
            return by_id
    return (
        await Command.where("project_id", project.id)
        .where_raw("LOWER(TRIM(label)) = ?", [text.lower()])
        .order_by("id")
        .first()
    )


class RunCommandTool(Tool):
    name = "run_command"
    description = (
        "Start a saved project command (see list_commands) in the calling agent's worktree. "
        "Restarts it if it is already running there. Returns the run id and status as JSON."
    )

    def schema(self):
        return RunCommandInput

    async def handle(self, arguments: dict) -> Response:
        project = await ProjectRepository().find_by_path(arguments["project_path"])
        if not project:
            return Response.text(
                f"Error: no Keera project found at path '{arguments['project_path']}'"
            )

        command = await _project_command(project, arguments["command"])
        if command is None:
            return Response.text(
                f"Error: no command '{arguments['command']}' in project '{project.name}'. "
                "Use list_commands to see available commands."
            )

        rules = await TaskRules.for_project(project.id)
        agent = rules.effective_actor(await task_actor(arguments.get("actor_agent_id"))).agent
        if agent is None or agent.project_id != project.id or agent.deleted_at:
            return Response.text(
                "Error: could not identify the calling agent in this project; "
                "pass actor_agent_id or send your agent token"
            )

        try:
            workspace = await CommandWorkspace.for_agent(project, agent.id)
        except CommandError as exc:
            return Response.text(f"Error: {exc.message}")

        run = await start_command_run(command, workspace)
        return Response.text(
            json.dumps(
                {
                    "run_id": run.id,
                    "status": run.status,
                    "command_id": command.id,
                    "name": command.label,
                    "command": command.command,
                    "cwd": run.cwd,
                },
                indent=2,
            )
        )


# ── tool list ─────────────────────────────────────────────────────────────────

KEERA_TOOLS = [
    *TASK_TOOLS,
    SendMessageTool,
    GetAgentMessagesTool,
    ListAgentsTool,
    SpawnAgentTool,
    GetOrchestratedAgentsTool,
    DeleteAgentTool,
    HeartbeatTool,
    ListCommandsTool,
    RunCommandTool,
]
