import { router, useHttp } from '@inertiajs/vue3'
import { useMutation, useQuery, useQueryCache } from '@pinia/colada'
import type { ComplexityModels, ComplexityThinkingLevels, GlobalSettings, ProviderDistribution } from '@/types/provider'

export const GLOBAL_SETTINGS_URL = '/api/global-settings'
export const GLOBAL_SETTINGS_QUERY_KEY = ['settings', 'global']
export const SETTINGS_OPEN_DIRECTORY_URL = '/api/settings/open-directory'

export interface GlobalSettingsUpdatePayload {
    max_agents_per_project?: number
    provider_models?: Record<string, string[]>
    default_provider?: string
    enforce_default_provider?: boolean
    provider_distribution?: ProviderDistribution
    distribution_providers?: string[]
    provider_enabled?: Record<string, boolean>
    provider_config_dirs?: Record<string, string>
    claude_separate_config_per_agent?: boolean
    complexity_models?: Record<string, ComplexityModels>
    complexity_thinking_levels?: Record<string, ComplexityThinkingLevels>
}

function extractHttpError(err: unknown, fallback: string): string {
    if (err instanceof Error && err.message) return err.message
    if (!err || typeof err !== 'object') return fallback
    const record = err as Record<string, unknown>
    if (typeof record.error === 'string' && record.error.trim()) return record.error
    const response = record.response as Record<string, unknown> | undefined
    const data = response?.data as Record<string, unknown> | undefined
    if (typeof data?.error === 'string' && data.error.trim()) return data.error
    if (record.errors && typeof record.errors === 'object') {
        const values = Object.values(record.errors as Record<string, unknown>)
        const first = values.find(v => typeof v === 'string' && v.trim())
        if (typeof first === 'string') return first
    }
    return fallback
}

export function useGlobalSettings() {
    const fetchRequest = useHttp<Record<string, never>, GlobalSettings>()

    return useQuery({
        key: GLOBAL_SETTINGS_QUERY_KEY,
        query: async () => {
            const response = await fetchRequest.get(GLOBAL_SETTINGS_URL)
            if (!response) throw new Error('Could not load global settings')
            return response
        },
        staleTime: 1000 * 15,
    })
}

export async function updateGlobalSettings(
    payload: GlobalSettingsUpdatePayload,
): Promise<GlobalSettings> {
    const request = useHttp<GlobalSettingsUpdatePayload, GlobalSettings>({ ...payload })
    let errorMessage = ''
    try {
        const response = await request.patch(GLOBAL_SETTINGS_URL, {
            onError: errors => {
                errorMessage = extractHttpError(errors, 'Save failed')
            },
        })
        if (errorMessage) throw new Error(errorMessage)
        if (!response) throw new Error('Save failed')
        return response
    } catch (err) {
        throw new Error(extractHttpError(err, errorMessage || 'Save failed'))
    }
}

export function useUpdateGlobalSettings() {
    const queryCache = useQueryCache()

    return useMutation({
        mutation: updateGlobalSettings,
        onSuccess: data => {
            queryCache.setQueryData(GLOBAL_SETTINGS_QUERY_KEY, data)
            router.reload({ only: ['global_settings'] })
        },
    })
}

export function useOpenSettingsDirectory() {
    return useMutation({
        mutation: async (path: string) => {
            const request = useHttp<{ path: string }, { data: { opened: string } }>({ path })
            let errorMessage = ''
            try {
                const response = await request.post(SETTINGS_OPEN_DIRECTORY_URL, {
                    onError: errors => {
                        errorMessage = extractHttpError(errors, 'Could not open folder')
                    },
                })
                if (errorMessage) throw new Error(errorMessage)
                if (!response) throw new Error('Could not open folder')
                return response.data
            } catch (err) {
                throw new Error(extractHttpError(err, errorMessage || 'Could not open folder'))
            }
        },
    })
}
