from fastapi_startkit.masoniteorm import Migration

from app.actions.seed_builtin_templates_action import SeedBuiltinTemplatesAction
from app.constant.templates import AGENT_TEMPLATES
from app.models.AgentTemplate import AgentTemplate


class SeedBuiltinAgentTemplates(Migration):
    async def up(self):
        await SeedBuiltinTemplatesAction().execute()
        for tpl in AGENT_TEMPLATES:
            existing = await (
                AgentTemplate.where("name", tpl.name)
                .where("is_builtin", True)
                .where_null("project_id")
                .first()
            )
            if existing is not None and not getattr(existing, "complexity", None):
                await AgentTemplate.where("id", existing.id).update({"complexity": tpl.complexity})

    async def down(self):
        pass
