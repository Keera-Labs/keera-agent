import uuid

from fastapi import WebSocket
from fastapi_startkit.application import app

from app.domain.settings.services.terminal_launch_service import TerminalLaunchService
from app.models.Project import Project
from app.services.command_workspace import CommandWorkspace
from app.services.process import CommandError
from app.terminal.manager import SHELL_SESSION_PREFIX, TerminalManager
from app.terminal.websocket_terminal import WebsocketTerminal
from app.utils.process_env import user_env

LOGIN_FLAG = "-l"


async def attach(
    websocket: WebSocket,
    project: str,
    worktree: str | None = None,
    profile: str | None = None,
):
    await websocket.accept()

    project_record = await Project.where("slug", project).first()
    if project_record is None:
        await websocket.close(code=1008, reason="Project not found")
        return

    try:
        workspace = await CommandWorkspace.resolve(project_record, worktree)
    except CommandError:
        await websocket.close(code=1008, reason="Unknown worktree")
        return

    if not workspace.cwd.is_dir():
        await websocket.close(code=1008, reason="Directory not found")
        return

    launch = await TerminalLaunchService().resolve_shell_launch(user_env(), profile_id=profile)
    terminals: TerminalManager = app().make("terminal")
    session_id = terminals.create(
        shell=launch.shell,
        cwd=str(workspace.cwd),
        env=launch.env,
        args=launch.args,
        session_id=f"{SHELL_SESSION_PREFIX}{uuid.uuid4()}",
    )
    bridge = WebsocketTerminal(websocket, terminals.get(session_id), close_on_exit=True)
    try:
        await bridge.run()
    finally:
        await terminals.close(session_id)
