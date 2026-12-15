import { useHttp } from '@inertiajs/vue3'
import { useMutation, useQuery, useQueryCache } from '@pinia/colada'
import { computed, toValue, type MaybeRefOrGetter } from 'vue'
import { SETTINGS_SUMMARY_QUERY_KEY } from '@/queries/settingsSummaryQuery'
import type { AgentFlags, AgentTemplate, TemplateComplexity } from '@/types/agent'

export const AGENT_TEMPLATES_QUERY_KEY = ['agent-templates']

export interface AgentTemplatePayload {
    name?: string
    description?: string | null
    agent_type?: string
    provider?: string
    complexity?: TemplateComplexity
    model?: string | null
    system_prompt?: string | null
    flags?: AgentFlags
    dangerously_skip_permissions?: boolean
    plan_mode?: boolean
}

export function scopedAgentTemplatesKey(projectId: number | null) {
    return ['agent-templates', projectId ?? 'global'] as const
}

function scopedUrl(projectId: number | null): string {
    return projectId !== null
        ? `/api/projects/${projectId}/agent-templates`
        : '/api/agent-templates'
}

async function fetchLegacyAgentTemplates(): Promise<AgentTemplate[]> {
    const res = await fetch('/api/agent-templates')
    if (!res.ok) throw new Error('Failed to fetch agent templates')
    return res.json()
}

export function useAgentTemplates() {
    const queryCache = useQueryCache()
    const query = useQuery({
        key: AGENT_TEMPLATES_QUERY_KEY,
        query: fetchLegacyAgentTemplates,
        staleTime: 1000 * 60 * 5,
    })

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

function initialPayload(): AgentTemplatePayload {
    return {
        name: undefined,
        description: undefined,
        agent_type: undefined,
        provider: undefined,
        complexity: undefined,
        model: undefined,
        system_prompt: undefined,
        flags: undefined,
        dangerously_skip_permissions: undefined,
        plan_mode: undefined,
    }
}

export function useScopedAgentTemplates(projectId: MaybeRefOrGetter<number | null>) {
    const queryCache = useQueryCache()
    const key = () => scopedAgentTemplatesKey(toValue(projectId))
    const baseUrl = () => scopedUrl(toValue(projectId))

    const fetchRequest = useHttp<Record<string, never>, AgentTemplate[]>()
    const createRequest = useHttp<AgentTemplatePayload, AgentTemplate>(initialPayload())
    const updateRequest = useHttp<AgentTemplatePayload, AgentTemplate>(initialPayload())
    const deleteRequest = useHttp<Record<string, never>, { ok: boolean }>()
    const resetRequest = useHttp<Record<string, never>, { ok: boolean; removed: number }>()
    const syncRequest = useHttp<Record<string, never>, { ok: boolean; synced: number }>()

    const query = useQuery({
        key,
        query: async () => {
            const response = await fetchRequest.get(baseUrl())
            return Array.isArray(response) ? response : []
        },
        staleTime: 1000 * 30,
    })

    async function invalidateAll() {
        await Promise.all([
            queryCache.invalidateQueries({ key: AGENT_TEMPLATES_QUERY_KEY }),
            queryCache.invalidateQueries({ key: key() }),
            queryCache.invalidateQueries({ key: SETTINGS_SUMMARY_QUERY_KEY }),
        ])
    }

    const createTemplate = useMutation({
        mutation: async (payload: AgentTemplatePayload) => {
            Object.assign(createRequest, payload)
            const target = typeof createRequest.transform === 'function'
                ? createRequest.transform(() => payload)
                : createRequest
            return target.post(baseUrl(), {
                onError: errors => {
                    throw new Error(extractErrorMessage(errors, 'Failed to create agent template'))
                },
            })
        },
        onSuccess: async () => {
            await invalidateAll()
        },
    })

    const updateTemplate = useMutation({
        mutation: async ({ id, payload }: { id: number; payload: AgentTemplatePayload }) => {
            Object.assign(updateRequest, payload)
            const target = typeof updateRequest.transform === 'function'
                ? updateRequest.transform(() => payload)
                : updateRequest
            return target.patch(`${baseUrl()}/${id}`, {
                onError: errors => {
                    throw new Error(extractErrorMessage(errors, 'Failed to save agent template'))
                },
            })
        },
        onSuccess: async () => {
            await invalidateAll()
        },
    })

    const deleteTemplate = useMutation({
        mutation: async (id: number) => {
            return deleteRequest.delete(`${baseUrl()}/${id}`, {
                onError: errors => {
                    throw new Error(extractErrorMessage(errors, 'Failed to delete agent template'))
                },
            })
        },
        onSuccess: async () => {
            await invalidateAll()
        },
    })

    const resetAllOverrides = useMutation({
        mutation: async () => {
            const pid = toValue(projectId)
            if (pid === null) return { ok: true, removed: 0 }
            return resetRequest.post(`/api/projects/${pid}/agent-templates/reset`, {
                onError: errors => {
                    throw new Error(extractErrorMessage(errors, 'Failed to reset project overrides'))
                },
            })
        },
        onSuccess: async () => {
            await invalidateAll()
        },
    })

    const syncDefaults = useMutation({
        mutation: async () => {
            return syncRequest.post('/api/agent-templates/sync-defaults', {
                onError: errors => {
                    throw new Error(extractErrorMessage(errors, 'Failed to sync default templates'))
                },
            })
        },
        onSuccess: async () => {
            await invalidateAll()
        },
    })

    return {
        templates: computed(() => query.data.value ?? []),
        isLoading: query.isLoading,
        refetch: query.refetch,
        createTemplate,
        updateTemplate,
        deleteTemplate,
        resetAllOverrides,
        syncDefaults,
    }
}

function extractErrorMessage(errors: unknown, fallback: string): string {
    if (errors && typeof errors === 'object') {
        const record = errors as Record<string, unknown>
        if (typeof record.error === 'string' && record.error) return record.error
        const first = Object.values(record).find(v => typeof v === 'string' && v.length > 0)
        if (typeof first === 'string') return first
    }
    return fallback
}
