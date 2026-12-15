from fastapi_startkit.masoniteorm import Migration


class CreateProjectPlugins(Migration):
    async def up(self):
        async with await self.schema.create("project_plugins") as table:
            table.increments("id")
            table.integer("project_id").index()
            table.string("plugin_slug").index()
            table.boolean("enabled").nullable()
            table.text("config").nullable()
            table.timestamps()
            table.unique(["project_id", "plugin_slug"])

    async def down(self):
        await self.schema.drop("project_plugins")
