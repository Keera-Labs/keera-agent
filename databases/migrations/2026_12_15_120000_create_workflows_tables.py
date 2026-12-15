from fastapi_startkit.masoniteorm import Migration


class CreateWorkflowsTables(Migration):
    async def up(self):
        async with await self.schema.create("workflows") as table:
            table.increments("id")
            table.string("slug").unique()
            table.string("name")
            table.text("description").nullable()
            table.json("steps")
            table.boolean("is_builtin").default(False)
            table.boolean("is_default").default(False)
            table.timestamps()

        async with await self.schema.create("project_workflows") as table:
            table.increments("id")
            table.integer("project_id").unsigned().unique()
            table.string("mode").default("global")
            table.integer("workflow_id").unsigned().nullable()
            table.json("custom_steps").nullable()
            table.timestamps()
            table.foreign("project_id").references("id").on("projects").on_delete("cascade")
            table.foreign("workflow_id").references("id").on("workflows").on_delete("set null")

        from app.domain.workflows.actions.workflow_seed_action import WorkflowSeedAction

        await WorkflowSeedAction.prepare().handle()

    async def down(self):
        await self.schema.drop_if_exists("project_workflows")
        await self.schema.drop_if_exists("workflows")
