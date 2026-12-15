from fastapi_startkit.fastapi import Router

from app.application.api.engineering_manager.controllers import (
    engineering_manager_controller,
)
from app.application.api.engineering_manager.controllers import (
    restart_controller as engineering_manager_restart_controller,
)
from app.application.api.github.controllers import webhook_controller as github_webhook_controller
from app.application.api.plugins.controllers import project_plugin_controller
from app.application.api.projects.controllers import (
    permission_controller as project_permission_controller,
)
from app.application.api.settings.controllers import (
    export_controller as settings_export_controller,
)
from app.application.api.settings.controllers import (
    general_controller as settings_general_controller,
)
from app.application.api.settings.controllers import (
    import_controller as settings_import_controller,
)
from app.application.api.settings.controllers import (
    keybindings_controller as settings_keybindings_controller,
)
from app.application.api.settings.controllers import (
    mcp_server_controller,
    project_mcp_server_controller,
)
from app.application.api.settings.controllers import (
    open_directory_controller as settings_open_directory_controller,
)
from app.application.api.settings.controllers import (
    reset_controller as settings_reset_controller,
)
from app.application.api.settings.controllers import (
    summary_controller as settings_summary_controller,
)
from app.application.api.settings.controllers import (
    terminal_controller as settings_terminal_controller,
)
from app.application.api.tasks.controllers import task_controller
from app.application.api.workflows.controllers import (
    project_workflow_controller,
    workflow_controller,
)
from app.controllers import (
    project_controller,
    project_task_rules_controller,
    project_visibility_controller,
    workspace_controller,
)

router = Router()

router.post("/api/github/webhook", github_webhook_controller.store)

router.get("/api/engineering-manager", engineering_manager_controller.show)
router.patch("/api/engineering-manager", engineering_manager_controller.update)
router.post("/api/engineering-manager/restart", engineering_manager_restart_controller.store)

router.get("/api/settings/summary", settings_summary_controller.show)
router.get("/api/settings/general", settings_general_controller.show)
router.patch("/api/settings/general", settings_general_controller.update)
router.get("/api/settings/export", settings_export_controller.show)
router.post("/api/settings/import", settings_import_controller.store)
router.post("/api/settings/reset", settings_reset_controller.store)
router.post("/api/settings/open-directory", settings_open_directory_controller.store)
router.get("/api/settings/terminal", settings_terminal_controller.show)
router.patch("/api/settings/terminal", settings_terminal_controller.update)
router.get("/api/settings/keybindings", settings_keybindings_controller.show)
router.patch("/api/settings/keybindings", settings_keybindings_controller.update)

router.get("/api/mcp-servers", mcp_server_controller.index)
router.post("/api/mcp-servers", mcp_server_controller.store)
router.patch("/api/mcp-servers/{server_id}", mcp_server_controller.update)
router.delete("/api/mcp-servers/{server_id}", mcp_server_controller.destroy)
router.get("/api/projects/{project_id}/mcp-servers", project_mcp_server_controller.index)
router.post("/api/projects/{project_id}/mcp-servers", project_mcp_server_controller.store)
router.patch(
    "/api/projects/{project_id}/mcp-servers/{server_id}", project_mcp_server_controller.update
)
router.delete(
    "/api/projects/{project_id}/mcp-servers/{server_id}", project_mcp_server_controller.destroy
)

router.get("/api/workflows", workflow_controller.index)
router.post("/api/workflows", workflow_controller.store)
router.patch("/api/workflows/{workflow_id}", workflow_controller.update)
router.delete("/api/workflows/{workflow_id}", workflow_controller.destroy)

router.get("/api/workspaces", workspace_controller.index)
router.post("/api/workspaces", workspace_controller.store)
router.patch("/api/workspaces/{workspace_id}", workspace_controller.update)
router.delete("/api/workspaces/{workspace_id}", workspace_controller.destroy)

router.get("/api/projects", project_controller.index)
router.get("/api/validate-path", project_controller.validate_path)
router.post("/api/projects", project_controller.store)
router.patch("/api/projects/{project_id}", project_controller.update)
router.delete("/api/projects/{project_id}", project_controller.destroy)
router.patch("/api/projects/{project_id}/visibility", project_visibility_controller.update)
router.get("/api/projects/{project_id}/task-rules", project_task_rules_controller.show)
router.put("/api/projects/{project_id}/task-rules", project_task_rules_controller.update)
router.get("/api/projects/{project_id}/workflow", project_workflow_controller.show)
router.put("/api/projects/{project_id}/workflow", project_workflow_controller.update)
router.delete("/api/projects/{project_id}/workflow", project_workflow_controller.destroy)
router.get("/api/projects/{project_id}/permissions", project_permission_controller.show)
router.patch("/api/projects/{project_id}/permissions", project_permission_controller.update)
router.post("/api/projects/{project_id}/upload-image", project_controller.upload_image)
router.post("/api/projects/{project_id}/open-directory", project_controller.open_directory)

router.get("/api/projects/{project_id}/tasks", task_controller.index)
router.post("/api/projects/{project_id}/tasks", task_controller.store)
router.patch("/api/tasks/{task_id}", task_controller.update)
router.delete("/api/tasks/{task_id}", task_controller.destroy)

router.get("/api/projects/{project_id}/plugins", project_plugin_controller.index)
router.patch("/api/projects/{project_id}/plugins/{slug}", project_plugin_controller.update)
router.delete("/api/projects/{project_id}/plugins/{slug}", project_plugin_controller.destroy)
