from fastapi.routing import APIRoute
from fastapi_startkit.masoniteorm.testing import DatabaseTransaction

from databases.factories.project_factory import ProjectFactory
from tests.test_case import TestCase

WILDCARD_PAGE_PATH = "/{project}"
TASK_API_PATHS = ("/api/projects/{project_id}/tasks", "/api/tasks/{task_id}")


class TestRouteOrder(TestCase, DatabaseTransaction):
    def _route_paths(self) -> list[str]:
        from bootstrap.application import app

        return [route.path for route in app.fastapi.routes if isinstance(route, APIRoute)]

    async def test_task_api_routes_register_before_the_wildcard_page_route(self):
        paths = self._route_paths()
        wildcard = paths.index(WILDCARD_PAGE_PATH)

        for path in TASK_API_PATHS:
            self.assertLess(paths.index(path), wildcard, path)

    async def test_task_api_path_returns_json_not_the_wildcard_page(self):
        project = await ProjectFactory.new().create()

        response = await self.get(f"/api/projects/{project.id}/tasks")

        response.assert_ok()
        self.assertNotIn("component", response.json())
        self.assertIsInstance(response.json()["data"], list)
