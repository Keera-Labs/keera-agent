import { useHttp } from '@inertiajs/vue3'
import { useQuery, useQueryCache } from '@pinia/colada'
import { computed } from 'vue'
import type { AgentTemplate } from '@/types/agent'
import { failWith } from '@/utils/http'

const AGENT_TEMPLATES_QUERY_KEY = ['agent-templates']

function fetchAgentTemplates(): Promise<AgentTemplate[]> {
    return useHttp<Record<string, never>, AgentTemplate[]>()
        .get('/api/agent-templates')
        .catch(failWith('Failed to fetch agent templates'))
}

export function useAgentTemplates() {
    const queryCache = useQueryCache()
    const query = useQuery({
        key: AGENT_TEMPLATES_QUERY_KEY,
        query: fetchAgentTemplates,
        staleTime: 1000 * 60 * 5,
    })

    // Written into the shared cache (not local state) so every consumer sees
    // the result of a create/update/delete without a refetch.
    function setAgentTemplates(templates: AgentTemplate[]) {
        queryCache.setQueryData(AGENT_TEMPLATES_QUERY_KEY, templates)
    }

    return {
        agentTemplates: computed(() => query.data.value ?? []),
        setAgentTemplates,
        isLoading: query.isLoading,
        refetch: query.refetch,
    }
}
