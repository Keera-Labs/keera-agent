from app.domain.agents.actions.agent_usage_report_store_action import AgentUsageReportStoreAction
from app.requests.agent_usage_report_request import AgentUsageReportRequest
from app.resources.agent_usage_report_resource import AgentUsageReportResource


async def store(body: AgentUsageReportRequest) -> AgentUsageReportResource:
    report = await AgentUsageReportStoreAction.prepare(body.agent_id, body.model_dump()).handle()
    return AgentUsageReportResource(report)
