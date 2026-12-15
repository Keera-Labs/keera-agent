from fastapi_startkit.masoniteorm import Migration


class AddGeneralSettingsToProjects(Migration):
    async def up(self):
        async with await self.schema.table("projects") as table:
            table.string("color").nullable()
            table.string("base_branch").nullable()
            table.string("worktrees_dir").nullable()

    async def down(self):
        connection = self.schema.get_connection()
        await connection.statement('ALTER TABLE "projects" DROP COLUMN "color"')
        await connection.statement('ALTER TABLE "projects" DROP COLUMN "base_branch"')
        await connection.statement('ALTER TABLE "projects" DROP COLUMN "worktrees_dir"')
