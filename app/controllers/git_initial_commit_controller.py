from fastapi.responses import JSONResponse

from app.actions.create_initial_commit_action import CreateInitialCommitAction
from app.services.process import CommandError
from app.utils.git_responses import git_error_response
from app.utils.project_paths import project_root


async def store(project_id: int):
    try:
        commit = await CreateInitialCommitAction.prepare(await project_root(project_id)).execute()
    except CommandError as e:
        return git_error_response(e)
    return JSONResponse(commit, status_code=201)
