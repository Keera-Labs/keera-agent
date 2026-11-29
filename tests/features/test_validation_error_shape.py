from fastapi.exceptions import RequestValidationError
from fastapi_startkit.masoniteorm.testing import DatabaseTransaction
from pydantic import BaseModel, ValidationError, field_validator

from app.exceptions.handlers import request_validation_errors
from app.exceptions.validation_errors import (
    GENERAL_FIELD,
    ValidationFailedError,
    field_error,
    general_error,
)
from app.services.git_repository import InvalidBase
from app.utils.git_responses import git_error_response
from databases.factories.workspace_factory import WorkspaceFactory
from tests.test_case import TestCase


class TestValidationErrorShape(TestCase, DatabaseTransaction):
    async def test_request_model_failures_are_keyed_by_field(self):
        workspace = await WorkspaceFactory.new().create()

        response = await self.patch(
            f"/api/workspaces/{workspace.id}", json={"claude_config_dir": "claude-work"}
        )

        response.assert_status(422)
        body = response.json()
        self.assertEqual(list(body["errors"]), ["claude_config_dir"])
        self.assertEqual(body["message"], body["errors"]["claude_config_dir"][0])

    def test_field_error_is_keyed_by_its_field(self):
        error = field_error("name", "Name is required")

        self.assertEqual(error.errors, {"name": ["Name is required"]})
        self.assertEqual(error.message, "Name is required")

    def test_general_error_uses_the_general_field(self):
        self.assertEqual(general_error("Nope").errors, {GENERAL_FIELD: ["Nope"]})

    def test_git_validation_failures_are_raised_as_validation_errors(self):
        with self.assertRaises(ValidationFailedError) as raised:
            git_error_response(InvalidBase("main"))

        self.assertIn(GENERAL_FIELD, raised.exception.errors)

    def test_value_error_prefix_is_stripped_and_failures_are_keyed_by_field(self):
        class Payload(BaseModel):
            path: str

            @field_validator("path")
            @classmethod
            def must_be_relative(cls, value: str) -> str:
                raise ValueError(f"'{value}' must be relative")

        with self.assertRaises(ValidationError) as raised:
            Payload(path="/etc")

        errors = request_validation_errors(
            RequestValidationError(
                [{**error, "loc": ("body", *error["loc"])} for error in raised.exception.errors()]
            )
        )

        self.assertEqual(errors, {"path": ["'/etc' must be relative"]})

    def test_nested_failures_are_keyed_by_their_dotted_path(self):
        errors = request_validation_errors(
            RequestValidationError(
                [{"loc": ("body", "items", 0, "name"), "msg": "Field required", "type": "missing"}]
            )
        )

        self.assertEqual(errors, {"items.0.name": ["Field required"]})

    async def test_api_requests_without_json_headers_get_a_422_not_a_redirect(self):
        response = await self.get("/api/projects/not-a-number/tasks")

        response.assert_status(422)
        self.assertIn("errors", response.json())
