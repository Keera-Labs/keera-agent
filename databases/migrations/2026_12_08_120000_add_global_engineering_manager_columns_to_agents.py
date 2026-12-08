from fastapi_startkit.masoniteorm import Migration


class AddGlobalEngineeringManagerColumnsToAgents(Migration):
    async def up(self):
        connection = self.schema.get_connection()
        await connection.statement('ALTER TABLE "agents" ADD COLUMN "project_id_next" INTEGER')
        await connection.statement('UPDATE "agents" SET "project_id_next" = "project_id"')
        await connection.statement('ALTER TABLE "agents" DROP COLUMN "project_id"')
        await connection.statement(
            'ALTER TABLE "agents" RENAME COLUMN "project_id_next" TO "project_id"'
        )
        await connection.statement('ALTER TABLE "agents" ADD COLUMN "working_directory" TEXT')

    async def down(self):
        connection = self.schema.get_connection()
        await connection.statement('ALTER TABLE "agents" DROP COLUMN "working_directory"')
        await connection.statement(
            'ALTER TABLE "agents" ADD COLUMN "project_id_next" INTEGER NOT NULL DEFAULT 0'
        )
        await connection.statement(
            'UPDATE "agents" SET "project_id_next" = COALESCE("project_id", 0)'
        )
        await connection.statement('ALTER TABLE "agents" DROP COLUMN "project_id"')
        await connection.statement(
            'ALTER TABLE "agents" RENAME COLUMN "project_id_next" TO "project_id"'
        )
