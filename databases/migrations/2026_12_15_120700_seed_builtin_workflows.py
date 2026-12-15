from fastapi_startkit.masoniteorm import Migration

from app.domain.workflows.actions.workflow_seed_action import WorkflowSeedAction


class SeedBuiltinWorkflows(Migration):
    async def up(self):
        await WorkflowSeedAction.prepare().handle()

    async def down(self):
        pass
