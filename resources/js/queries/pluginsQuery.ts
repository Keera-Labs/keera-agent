import { useHttp } from '@inertiajs/vue3'
import { useMutation, useQuery, useQueryCache } from '@pinia/colada'
import { computed, toValue, type MaybeRefOrGetter } from 'vue'
import { SETTINGS_SUMMARY_QUERY_KEY } from '@/queries/settingsSummaryQuery'

export const GLOBAL_PLUGINS_QUERY_KEY = ['plugins'] as const
export const PROJECT_PLUGINS_QUERY_KEY = ['project-plugins'] as const

export function projectPluginsQueryKey(projectId: number) {
    return [...PROJECT_PLUGINS_QUERY_KEY, projectId] as const
}

export interface PluginConfigField {
    key: string
    label: string
    description?: string
    type: 'string' | 'boolean'
    placeholder?: string
    default?: string | boolean
}

export type PluginConfigValue = string | boolean | number | null

export interface GlobalPluginItem {
    slug: string
    name: string
    description: string | null
    version: string | null
    path: string | null
    source: 'builtin' | 'custom'
    config: Record<string, PluginConfigValue>
    config_schema: PluginConfigField[]
    active: boolean
}

export interface ProjectPluginItem {
    slug: string
    name: string
    description: string | null
    version: string | null
    path: string | null
    source: 'builtin' | 'custom'
    config_schema: PluginConfigField[]
    global_active: boolean
    enabled: boolean | null
    effective_enabled: boolean
    config: Record<string, PluginConfigValue>
}

interface GlobalPluginsResponse {
    data: GlobalPluginItem[]
}

interface GlobalPluginResponse {
    data: GlobalPluginItem
}

interface ProjectPluginsResponse {
    data: ProjectPluginItem[]
}

interface ProjectPluginResponse {
    data: ProjectPluginItem
}

export interface ProjectPluginPatchPayload {
    enabled?: boolean | null
    config?: Record<string, PluginConfigValue>
}

function extractHttpError(errors: unknown, fallback: string): Error {
    if (errors && typeof errors === 'object') {
        const record = errors as Record<string, unknown>
        if (typeof record.error === 'string' && record.error) {
            return new Error(record.error)
        }
        for (const value of Object.values(record)) {
            if (typeof value === 'string' && value) {
                return new Error(value)
            }
        }
    }
    return new Error(fallback)
}

export function useGlobalPlugins() {
    const queryCache = useQueryCache()
    const listHttp = useHttp<Record<string, never>, GlobalPluginsResponse>()
    const registerHttp = useHttp<{ path: string }, GlobalPluginResponse>({ path: '' })
    const toggleHttp = useHttp<Record<string, never>, GlobalPluginResponse>()
    const uninstallHttp = useHttp<Record<string, never>, GlobalPluginResponse>()

    const query = useQuery({
        key: GLOBAL_PLUGINS_QUERY_KEY,
        query: async () => {
            const response = await listHttp.get('/api/plugins')
            return response?.data ?? []
        },
    })

    const plugins = computed<GlobalPluginItem[]>(() => query.data.value ?? [])

    function invalidateAll() {
        queryCache.invalidateQueries({ key: GLOBAL_PLUGINS_QUERY_KEY })
        queryCache.invalidateQueries({ key: PROJECT_PLUGINS_QUERY_KEY })
        queryCache.invalidateQueries({ key: SETTINGS_SUMMARY_QUERY_KEY })
    }

    const togglePlugin = useMutation({
        mutation: async ({ slug, active }: { slug: string; active: boolean }) => {
            const action = active ? 'activate' : 'deactivate'
            const response = await toggleHttp.post(`/api/plugins/${slug}/${action}`, {
                onError: errors => {
                    throw extractHttpError(errors, `Could not ${action} plugin.`)
                },
            })
            if (!response?.data) {
                throw new Error(`Could not ${action} plugin.`)
            }
            return response.data
        },
        onSuccess: updated => {
            const current = query.data.value ?? []
            queryCache.setQueryData(
                GLOBAL_PLUGINS_QUERY_KEY,
                current.map(item => (item.slug === updated.slug ? updated : item)),
            )
            invalidateAll()
        },
    })

    const registerPlugin = useMutation({
        mutation: async (path: string) => {
            registerHttp.path = path
            const response = await registerHttp.post('/api/plugins', {
                onError: errors => {
                    throw extractHttpError(errors, 'Could not register custom plugin.')
                },
            })
            if (!response?.data) {
                throw new Error('Could not register custom plugin.')
            }
            return response.data
        },
        onSuccess: () => {
            invalidateAll()
        },
    })

    const uninstallPlugin = useMutation({
        mutation: async (slug: string) => {
            const response = await uninstallHttp.post(`/api/plugins/${slug}/uninstall`, {
                onError: errors => {
                    throw extractHttpError(errors, 'Could not uninstall plugin.')
                },
            })
            return response?.data
        },
        onSuccess: () => {
            invalidateAll()
        },
    })

    return {
        plugins,
        isLoading: query.isLoading,
        error: query.error,
        refetch: query.refetch,
        togglePlugin,
        registerPlugin,
        uninstallPlugin,
    }
}

export function useProjectPlugins(projectId: MaybeRefOrGetter<number | null>) {
    const queryCache = useQueryCache()
    const listHttp = useHttp<Record<string, never>, ProjectPluginsResponse>()
    const patchHttp = useHttp<ProjectPluginPatchPayload, ProjectPluginResponse>({})
    const deleteHttp = useHttp<Record<string, never>, void>()

    const enabled = () => toValue(projectId) !== null
    const key = () => {
        const id = toValue(projectId)
        return id === null ? ([...PROJECT_PLUGINS_QUERY_KEY, 'none'] as const) : projectPluginsQueryKey(id)
    }

    const query = useQuery({
        key,
        enabled,
        query: async () => {
            const id = toValue(projectId)
            if (id === null) return []
            const response = await listHttp.get(`/api/projects/${id}/plugins`)
            return response?.data ?? []
        },
    })

    const plugins = computed<ProjectPluginItem[]>(() => query.data.value ?? [])

    function invalidateProject(id: number) {
        queryCache.invalidateQueries({ key: projectPluginsQueryKey(id) })
        queryCache.invalidateQueries({ key: SETTINGS_SUMMARY_QUERY_KEY })
    }

    const updatePlugin = useMutation({
        mutation: async ({
            slug,
            payload,
        }: {
            slug: string
            payload: ProjectPluginPatchPayload
        }) => {
            const id = toValue(projectId)
            if (id === null) throw new Error('No project selected.')
            delete patchHttp.enabled
            delete patchHttp.config
            if ('enabled' in payload) patchHttp.enabled = payload.enabled
            if ('config' in payload) patchHttp.config = payload.config
            const response = await patchHttp.patch(`/api/projects/${id}/plugins/${slug}`, {
                onError: errors => {
                    throw extractHttpError(errors, 'Could not update project plugin.')
                },
            })
            if (!response?.data) {
                throw new Error('Could not update project plugin.')
            }
            return { id, item: response.data }
        },
        onSuccess: ({ id, item }) => {
            const current = query.data.value ?? []
            queryCache.setQueryData(
                projectPluginsQueryKey(id),
                current.map(entry => (entry.slug === item.slug ? item : entry)),
            )
            invalidateProject(id)
        },
    })

    const resetPlugin = useMutation({
        mutation: async (slug: string) => {
            const id = toValue(projectId)
            if (id === null) throw new Error('No project selected.')
            await deleteHttp.delete(`/api/projects/${id}/plugins/${slug}`, {
                onError: errors => {
                    throw extractHttpError(errors, 'Could not reset plugin override.')
                },
            })
            return id
        },
        onSuccess: id => {
            invalidateProject(id)
        },
    })

    return {
        plugins,
        isLoading: query.isLoading,
        error: query.error,
        refetch: query.refetch,
        updatePlugin,
        resetPlugin,
    }
}
