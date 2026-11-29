from fastapi.responses import Response
from fastapi_startkit.jsonapi import ResourceCollection

from app.application.api.tasks.requests.task_request import TaskStoreRequest, TaskUpdateRequest
from app.application.api.tasks.resources.task_resource import TaskResource
from app.domain.tasks.actions.task_delete_action import TaskDeleteAction
from app.domain.tasks.actions.task_store_action import TaskStoreAction
from app.domain.tasks.actions.task_update_action import TaskUpdateAction
from app.domain.tasks.repositories.task_repository import TaskRepository


async def index(project_id: int) -> ResourceCollection:
    tasks = await TaskRepository().recently_active_for_project(project_id)
    return TaskResource.collection(tasks)


async def store(body: TaskStoreRequest, project_id: int) -> TaskResource:
    task = await TaskStoreAction.prepare(project_id, body.model_dump()).handle()
    return TaskResource(task)


async def update(request: TaskUpdateRequest, task_id: int) -> TaskResource:
    task = await TaskUpdateAction.prepare(task_id, request.model_dump(exclude_unset=True)).handle()
    return TaskResource(task)


async def destroy(task_id: int) -> Response:
    await TaskDeleteAction.prepare(task_id).handle()
    return Response(status_code=204)
