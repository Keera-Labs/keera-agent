import unittest
from types import SimpleNamespace

from app.domain.workflows.services.workflow_resolver import resolve_effective_workflow


def _fake_workflow(
    workflow_id: int,
    slug: str,
    name: str,
    steps: list[dict],
    is_default: bool = False,
):
    return SimpleNamespace(
        id=workflow_id,
        slug=slug,
        name=name,
        is_default=is_default,
        normalized_steps=lambda: list(steps),
    )


def _fake_override(
    project_id: int,
    mode: str,
    workflow_id: int | None = None,
    custom_steps: list[dict] | None = None,
):
    return SimpleNamespace(
        project_id=project_id,
        mode=mode,
        workflow_id=workflow_id,
        normalized_custom_steps=lambda: list(custom_steps) if custom_steps is not None else None,
    )


class TestWorkflowResolver(unittest.TestCase):
    def setUp(self) -> None:
        self.full_steps = [
            {
                "id": "build",
                "name": "Build",
                "role": "Software Engineer",
                "pass_condition": "tests pass",
                "fail_action": None,
            },
            {
                "id": "merge",
                "name": "Merge",
                "role": "You",
                "pass_condition": "you approve the PR",
                "fail_action": "ask me",
            },
        ]
        self.quick_steps = [
            {
                "id": "build",
                "name": "Build",
                "role": "Software Engineer",
                "pass_condition": "tests pass",
                "fail_action": None,
            },
        ]
        self.full = _fake_workflow(1, "full", "Full review", self.full_steps, is_default=True)
        self.quick = _fake_workflow(2, "quick", "Quick", self.quick_steps, is_default=False)

    def test_falls_back_to_global_default_when_no_override(self):
        resolved = resolve_effective_workflow(42, None, [self.full, self.quick])

        self.assertEqual(resolved.project_id, 42)
        self.assertEqual(resolved.mode, "global")
        self.assertEqual(resolved.source, "global")
        self.assertFalse(resolved.is_override)
        self.assertEqual(resolved.workflow.id, 1)
        self.assertEqual(resolved.steps, self.full_steps)

    def test_resolves_selected_non_default_global_workflow_as_override(self):
        override = _fake_override(42, mode="global", workflow_id=2)

        resolved = resolve_effective_workflow(42, override, [self.full, self.quick])

        self.assertEqual(resolved.mode, "global")
        self.assertEqual(resolved.source, "global")
        self.assertTrue(resolved.is_override)
        self.assertEqual(resolved.workflow.id, 2)
        self.assertEqual(resolved.steps, self.quick_steps)

    def test_resolves_selected_default_global_workflow_as_non_override(self):
        override = _fake_override(42, mode="global", workflow_id=1)

        resolved = resolve_effective_workflow(42, override, [self.full, self.quick])

        self.assertEqual(resolved.mode, "global")
        self.assertFalse(resolved.is_override)
        self.assertEqual(resolved.workflow.id, 1)
        self.assertEqual(resolved.steps, self.full_steps)

    def test_resolves_custom_steps_override(self):
        custom_steps = [
            {
                "id": "lint",
                "name": "Lint",
                "role": "Software Engineer",
                "pass_condition": "linter passes",
                "fail_action": "fix lint",
            }
        ]
        override = _fake_override(42, mode="custom", workflow_id=2, custom_steps=custom_steps)

        resolved = resolve_effective_workflow(42, override, [self.full, self.quick])

        self.assertEqual(resolved.mode, "custom")
        self.assertEqual(resolved.source, "custom")
        self.assertTrue(resolved.is_override)
        self.assertEqual(resolved.workflow.id, 2)
        self.assertEqual(resolved.steps, custom_steps)

    def test_falls_back_to_default_when_referenced_workflow_was_deleted(self):
        override = _fake_override(42, mode="global", workflow_id=999)

        resolved = resolve_effective_workflow(42, override, [self.full, self.quick])

        self.assertEqual(resolved.mode, "global")
        self.assertFalse(resolved.is_override)
        self.assertEqual(resolved.workflow.id, 1)
        self.assertEqual(resolved.steps, self.full_steps)
