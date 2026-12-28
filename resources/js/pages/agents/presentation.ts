import { agentAvatarColor as resolveAgentAvatarColor } from '@/utils/agentColor'
import { AGENT_TYPE_LABELS } from '@/types/agent'
import type { ProjectAgent } from '@/queries/agentQuery'

export const PLACEHOLDER = '—'

export function agentInitials(name: string): string {
    return name.slice(0, 2).toUpperCase()
}

export function agentAvatarColor(agent: ProjectAgent): string {
    return resolveAgentAvatarColor(agent.name, agent.agent_type)
}

export function agentRoleLabel(agent: ProjectAgent): string {
    return AGENT_TYPE_LABELS[agent.agent_type] ?? agent.agent_type
}
