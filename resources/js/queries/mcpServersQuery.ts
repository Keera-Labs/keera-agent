import { useHttp } from '@inertiajs/vue3'
import { useMutation, useQuery, useQueryCache } from '@pinia/colada'
import { computed, toValue, type MaybeRefOrGetter } from 'vue'
import { SETTINGS_SUMMARY_QUERY_KEY } from '@/queries/settingsSummaryQuery'

export type McpTransport = 'stdio' | 'http'
export type McpProvider = 'claude' | 'codex' | 'gemini'
export type McpSource = 'user' | 'plugin'

export const MCP_PROVIDERS: { id: McpProvider; label: string }[] = [
    { id: 'claude', label: 'Claude' },
    { id: 'codex', label: 'Codex' },
    { id: 'gemini', label: 'Gemini' },
]

export interface McpServerAttributes {
    project_id: number | null
    name: string
    transport: McpTransport
    command: string | null
    args: string[]
    url: string | null
    env: Record<string, string>
    enabled: boolean
    providers: McpProvider[]
    source: McpSource
    created_at?: string | null
    updated_at?: string | null
}

export interface ProjectMcpServerAttributes extends McpServerAttributes {
    scope: 'global' | 'project'
    effective_enabled: boolean
    has_override: boolean
    override_enabled: boolean | null
}

export interface McpServer extends McpServerAttributes {
    id: number
}

export interface ProjectMcpServer extends ProjectMcpServerAttributes {
    id: number
}

interface JsonApiResource<T> {
    id: number | string
    type: string
    attributes: T
}

interface McpServerListResponse {
    data: JsonApiResource<McpServerAttributes>[]
}

interface McpServerSingleResponse {
    data: JsonApiResource<McpServerAttributes>
}

interface ProjectMcpServerListResponse {
    data: JsonApiResource<ProjectMcpServerAttributes>[]
}

interface ProjectMcpServerSingleResponse {
    data: JsonApiResource<ProjectMcpServerAttributes>
}

export interface McpServerStorePayload {
    name: string
    transport: McpTransport
    command?: string | null
    args?: string[]
    url?: string | null
    env?: Record<string, string>
    enabled?: boolean
    providers?: McpProvider[]
    source?: McpSource
}

export interface McpServerUpdatePayload {
    name?: string
    transport?: McpTransport
    command?: string | null
    args?: string[]
    url?: string | null
    env?: Record<string, string>
    enabled?: boolean
    providers?: McpProvider[]
    source?: McpSource
}

export const GLOBAL_MCP_SERVERS_URL = '/api/mcp-servers'
export const GLOBAL_MCP_SERVERS_QUERY_KEY = ['settings', 'mcp-servers', 'global'] as const

export function projectMcpServersQueryKey(projectId: number | null) {
    return ['settings', 'mcp-servers', 'project', projectId] as const
}

function mapMcpServer(item: JsonApiResource<McpServerAttributes>): McpServer {
    return {
        id: Number(item.id),
        ...item.attributes,
    }
}

function mapProjectMcpServer(item: JsonApiResource<ProjectMcpServerAttributes>): ProjectMcpServer {
    return {
        id: Number(item.id),
        ...item.attributes,
    }
}

export function formatMcpCommand(server: Pick<McpServer, 'transport' | 'command' | 'args' | 'url'>): string {
    if (server.transport === 'http') {
        return server.url ?? ''
    }
    return [server.command ?? '', ...(server.args ?? [])].filter(Boolean).join(' ')
}

export function isMcpServerConfigured(server: Pick<McpServer, 'transport' | 'command' | 'url'>): boolean {
    if (server.transport === 'http') {
        return Boolean(server.url && server.url.trim().length > 0)
    }
    return Boolean(server.command && server.command.trim().length > 0)
}

function extractHttpError(errors: Record<string, string>, fallback: string): Error {
    const first = Object.values(errors).find(Boolean)
    return new Error(first || fallback)
}

export function useGlobalMcpServers() {
    const queryCache = useQueryCache()
    const fetchRequest = useHttp<Record<string, never>, McpServerListResponse>()

    const query = useQuery({
        key: GLOBAL_MCP_SERVERS_QUERY_KEY,
        query: async () => {
            const response = await fetchRequest.get(GLOBAL_MCP_SERVERS_URL)
            return (response?.data ?? []).map(mapMcpServer)
        },
        staleTime: 1000 * 30,
    })

    const servers = computed(() => query.data.value ?? [])

    async function invalidateAll() {
        await Promise.all([
            queryCache.invalidateQueries({ key: ['settings', 'mcp-servers'] }),
            queryCache.invalidateQueries({ key: SETTINGS_SUMMARY_QUERY_KEY }),
        ])
    }

    const createServer = useMutation({
        mutation: async (payload: McpServerStorePayload) => {
            const request = useHttp<McpServerStorePayload, McpServerSingleResponse>(payload)
            const response = await request.post(GLOBAL_MCP_SERVERS_URL, {
                onError: errors => {
                    throw extractHttpError(errors, 'Failed to add MCP server')
                },
            })
            return response?.data ? mapMcpServer(response.data) : null
        },
        onSuccess: invalidateAll,
    })

    const updateServer = useMutation({
        mutation: async ({ id, payload }: { id: number; payload: McpServerUpdatePayload }) => {
            const request = useHttp<McpServerUpdatePayload, McpServerSingleResponse>(payload)
            const response = await request.patch(`${GLOBAL_MCP_SERVERS_URL}/${id}`, {
                onError: errors => {
                    throw extractHttpError(errors, 'Failed to update MCP server')
                },
            })
            return response?.data ? mapMcpServer(response.data) : null
        },
        onSuccess: invalidateAll,
    })

    const deleteServer = useMutation({
        mutation: async (id: number) => {
            const request = useHttp<Record<string, never>, void>()
            await request.delete(`${GLOBAL_MCP_SERVERS_URL}/${id}`, {
                onError: errors => {
                    throw extractHttpError(errors, 'Failed to delete MCP server')
                },
            })
        },
        onSuccess: invalidateAll,
    })

    return {
        servers,
        isLoading: query.isLoading,
        error: query.error,
        refetch: query.refetch,
        createServer,
        updateServer,
        deleteServer,
    }
}

export function useProjectMcpServers(projectId: MaybeRefOrGetter<number | null>) {
    const queryCache = useQueryCache()
    const fetchRequest = useHttp<Record<string, never>, ProjectMcpServerListResponse>()

    const enabled = () => toValue(projectId) !== null
    const baseUrl = () => `/api/projects/${toValue(projectId)}/mcp-servers`

    const query = useQuery({
        key: () => projectMcpServersQueryKey(toValue(projectId)),
        query: async () => {
            const response = await fetchRequest.get(baseUrl())
            return (response?.data ?? []).map(mapProjectMcpServer)
        },
        enabled,
        staleTime: 1000 * 30,
    })

    const servers = computed(() => query.data.value ?? [])

    async function invalidateAll() {
        await Promise.all([
            queryCache.invalidateQueries({ key: ['settings', 'mcp-servers'] }),
            queryCache.invalidateQueries({ key: SETTINGS_SUMMARY_QUERY_KEY }),
        ])
    }

    const createServer = useMutation({
        mutation: async (payload: McpServerStorePayload) => {
            const request = useHttp<McpServerStorePayload, ProjectMcpServerSingleResponse>(payload)
            const response = await request.post(baseUrl(), {
                onError: errors => {
                    throw extractHttpError(errors, 'Failed to add project MCP server')
                },
            })
            return response?.data ? mapProjectMcpServer(response.data) : null
        },
        onSuccess: invalidateAll,
    })

    const updateServer = useMutation({
        mutation: async ({
            serverId,
            payload,
        }: {
            serverId: number
            payload: McpServerUpdatePayload
        }) => {
            const request = useHttp<McpServerUpdatePayload, ProjectMcpServerSingleResponse>(payload)
            const response = await request.patch(`${baseUrl()}/${serverId}`, {
                onError: errors => {
                    throw extractHttpError(errors, 'Failed to update project MCP server')
                },
            })
            return response?.data ? mapProjectMcpServer(response.data) : null
        },
        onSuccess: invalidateAll,
    })

    const deleteServer = useMutation({
        mutation: async (serverId: number) => {
            const request = useHttp<Record<string, never>, void>()
            await request.delete(`${baseUrl()}/${serverId}`, {
                onError: errors => {
                    throw extractHttpError(errors, 'Failed to update project MCP server')
                },
            })
        },
        onSuccess: invalidateAll,
    })

    return {
        servers,
        isLoading: query.isLoading,
        error: query.error,
        refetch: query.refetch,
        createServer,
        updateServer,
        deleteServer,
    }
}
