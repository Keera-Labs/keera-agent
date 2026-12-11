import { useHttp } from '@inertiajs/vue3'
import { useMutation, useQuery, useQueryCache } from '@pinia/colada'
import { computed } from 'vue'
import { useRefetchInterval } from '@/composables/useRefetchInterval'
import { sidebarSocketConnected } from '@/composables/sidebarSocketStatus'
import type { AgentStatus, AttentionKind } from '@/queries/agentQuery'

export const ENGINEERING_MANAGER_QUERY_KEY = ['engineering-manager'] as const

export interface EngineeringManager {
    id: number
    name: string
    agent_type: string
    provider: string
    model: string
    thinking_level: string | null
    working_directory: string
    system_prompt: string
    status: AgentStatus
    attention_kind: AttentionKind | null
    attention_prompt: string | null
    dangerously_skip_permissions: boolean
    has_session: boolean
    session_id: string | null
    is_live: boolean
    updated_at: string | null
}

export interface EngineeringManagerUpdatePayload {
    working_directory?: string
    system_prompt?: string
    provider?: string
    model?: string
    thinking_level?: string | null
    dangerously_skip_permissions?: boolean
    create_directory?: boolean
}

type EngineeringManagerResponse = {
    data?: {
        id?: string | number
        attributes?: Record<string, unknown>
    }
} & Record<string, unknown>

export function normalizeEngineeringManager(payload: EngineeringManagerResponse): EngineeringManager {
    const resource = payload?.data ?? payload
    const attr = (resource?.attributes ?? resource ?? {}) as Record<string, unknown>
    return {
        id: Number(attr.id ?? resource?.id ?? 0),
        name: String(attr.name ?? 'Engineering Manager'),
        agent_type: String(attr.agent_type ?? 'engineering_manager'),
        provider: String(attr.provider ?? 'claude'),
        model: String(attr.model ?? ''),
        thinking_level: (attr.thinking_level as string | null) ?? null,
        working_directory: String(attr.working_directory ?? '~/keera-engineering-manager'),
        system_prompt: String(attr.system_prompt ?? ''),
        status: (attr.status as AgentStatus) ?? 'idle',
        attention_kind: (attr.attention_kind as AttentionKind | null) ?? null,
        attention_prompt: (attr.attention_prompt as string | null) ?? null,
        dangerously_skip_permissions: Boolean(attr.dangerously_skip_permissions ?? true),
        has_session: Boolean(attr.has_session ?? false),
        session_id: (attr.session_id as string | null) ?? null,
        is_live: Boolean(attr.is_live ?? false),
        updated_at: (attr.updated_at as string | null) ?? null,
    }
}

function extractServerError(err: unknown): string | null {
    if (!err || typeof err !== 'object') return null
    const record = err as Record<string, unknown>
    if (typeof record.error === 'string' && record.error.trim()) return record.error
    const response = record.response as Record<string, unknown> | undefined
    const rawData = response?.data
    if (typeof rawData === 'string') {
        try {
            const parsed = JSON.parse(rawData) as Record<string, unknown>
            if (typeof parsed?.error === 'string' && parsed.error.trim()) return parsed.error
        } catch {
            return null
        }
    } else if (rawData && typeof rawData === 'object') {
        const dataRecord = rawData as Record<string, unknown>
        if (typeof dataRecord.error === 'string' && dataRecord.error.trim()) return dataRecord.error
    }
    return null
}

export function useEngineeringManager() {
    const queryCache = useQueryCache()
    const fetchRequest = useHttp<Record<string, never>, EngineeringManagerResponse>()
    const updateRequest = useHttp<EngineeringManagerUpdatePayload, EngineeringManagerResponse>({
        working_directory: undefined,
        system_prompt: undefined,
        provider: undefined,
        model: undefined,
        thinking_level: undefined,
        dangerously_skip_permissions: undefined,
        create_directory: undefined,
    })
    const restartRequest = useHttp<Record<string, never>, EngineeringManagerResponse>()

    const query = useQuery({
        key: ENGINEERING_MANAGER_QUERY_KEY,
        query: async () => {
            const response = await fetchRequest.get('/api/engineering-manager')
            return normalizeEngineeringManager(response)
        },
        staleTime: 1000 * 5,
    })
    useRefetchInterval(query.refetch, 1000 * 10, () => !sidebarSocketConnected.value)

    const update = useMutation({
        mutation: async (payload: EngineeringManagerUpdatePayload) => {
            Object.assign(updateRequest, payload)
            try {
                const response = await updateRequest.transform(() => payload).patch('/api/engineering-manager', {
                    onError: errors => {
                        const message = extractServerError(errors) ?? 'Failed to update Engineering Manager settings'
                        throw new Error(message, { cause: errors })
                    },
                })
                return normalizeEngineeringManager(response)
            } catch (err) {
                const message = extractServerError(err)
                if (message) throw new Error(message, { cause: err })
                throw err
            }
        },
        onSuccess: data => {
            queryCache.setQueryData(ENGINEERING_MANAGER_QUERY_KEY, data)
        },
    })

    const restart = useMutation({
        mutation: async () => {
            const response = await restartRequest.post('/api/engineering-manager/restart')
            return normalizeEngineeringManager(response)
        },
        onSuccess: data => {
            queryCache.setQueryData(ENGINEERING_MANAGER_QUERY_KEY, data)
        },
    })

    const engineeringManager = computed(() => query.data.value ?? null)

    return {
        engineeringManager,
        isLoading: query.isLoading,
        refetch: query.refetch,
        update,
        restart,
    }
}
