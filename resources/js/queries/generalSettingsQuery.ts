import { useHttp } from '@inertiajs/vue3'
import { useMutation, useQuery, useQueryCache } from '@pinia/colada'
import { computed } from 'vue'
import { SETTINGS_SUMMARY_QUERY_KEY } from '@/queries/settingsSummaryQuery'

export const GENERAL_SETTINGS_URL = '/api/settings/general'
export const SETTINGS_EXPORT_URL = '/api/settings/export'
export const SETTINGS_IMPORT_URL = '/api/settings/import'
export const SETTINGS_RESET_URL = '/api/settings/reset'
export const GENERAL_SETTINGS_QUERY_KEY = ['settings', 'general']

export type OnLaunchOption = 'last_workspace' | 'tasks' | 'inbox'
export type OnAgentQuestionOption = 'wait' | 'continue_30m'
export type IdleStopOption = '15' | '30' | 'never'

export interface NotifyOnSettings {
    agent_asks: boolean
    task_done: boolean
    task_failed: boolean
    pr_ready: boolean
}

export interface GeneralSettings {
    on_launch: OnLaunchOption
    restore_sessions: boolean
    max_agents_running: number
    on_agent_question: OnAgentQuestionOption
    idle_stop_minutes: IdleStopOption
    notify_on: NotifyOnSettings
    notification_sound: boolean
    projects_folder: string
    default_base_branch: string
    auto_clean_worktrees: boolean
    app_version: string
}

export type GeneralSettingsPatch = Partial<Omit<GeneralSettings, 'app_version' | 'notify_on'>> & {
    notify_on?: Partial<NotifyOnSettings>
}

type FlatJsonValue = string | number | boolean | null
type NestedJsonValue = FlatJsonValue | FlatJsonValue[] | { [key: string]: FlatJsonValue | FlatJsonValue[] }
export type JsonObject = { [key: string]: NestedJsonValue | { [key: string]: NestedJsonValue } }

export interface SettingsExportPayload {
    version: number
    exported_at: string
    settings: JsonObject
}

interface GeneralSettingsResponse {
    data: GeneralSettings
}

interface SettingsExportResponse {
    data: SettingsExportPayload
}

interface SettingsImportResponse {
    data: {
        imported_keys: string[]
        general: GeneralSettings
    }
}

interface SettingsResetResponse {
    data: {
        general: GeneralSettings
    }
}

export const DEFAULT_GENERAL_SETTINGS: GeneralSettings = {
    on_launch: 'last_workspace',
    restore_sessions: true,
    max_agents_running: 3,
    on_agent_question: 'wait',
    idle_stop_minutes: '30',
    notify_on: {
        agent_asks: true,
        task_done: true,
        task_failed: true,
        pr_ready: false,
    },
    notification_sound: true,
    projects_folder: '~/code',
    default_base_branch: 'main',
    auto_clean_worktrees: true,
    app_version: '0.1.0',
}

export function useGeneralSettings() {
    const queryCache = useQueryCache()
    const fetchHttp = useHttp<Record<string, never>, GeneralSettingsResponse>()
    const exportHttp = useHttp<Record<string, never>, SettingsExportResponse>()

    const query = useQuery({
        key: GENERAL_SETTINGS_QUERY_KEY,
        query: async () => {
            const response = await fetchHttp.get(GENERAL_SETTINGS_URL)
            return response?.data ?? DEFAULT_GENERAL_SETTINGS
        },
        staleTime: 1000 * 30,
    })

    const settings = computed<GeneralSettings>(() => ({
        ...DEFAULT_GENERAL_SETTINGS,
        ...(query.data.value ?? {}),
        notify_on: {
            ...DEFAULT_GENERAL_SETTINGS.notify_on,
            ...(query.data.value?.notify_on ?? {}),
        },
    }))

    const saveMutation = useMutation({
        mutation: async (patch: GeneralSettingsPatch) => {
            const patchHttp = useHttp<GeneralSettingsPatch, GeneralSettingsResponse>(patch)
            const response = await patchHttp.patch(GENERAL_SETTINGS_URL)
            if (!response?.data) throw new Error('Failed to save general settings')
            return response.data
        },
        onSuccess: updated => {
            queryCache.setQueryData(GENERAL_SETTINGS_QUERY_KEY, updated)
            queryCache.invalidateQueries({ key: SETTINGS_SUMMARY_QUERY_KEY })
        },
    })

    const importMutation = useMutation({
        mutation: async (payload: JsonObject) => {
            const importHttp = useHttp<{ settings: JsonObject }, SettingsImportResponse>({
                settings: payload,
            })
            const response = await importHttp.post(SETTINGS_IMPORT_URL)
            if (!response?.data) throw new Error('Failed to import settings')
            return response.data
        },
        onSuccess: result => {
            queryCache.setQueryData(GENERAL_SETTINGS_QUERY_KEY, result.general)
            queryCache.invalidateQueries({ key: SETTINGS_SUMMARY_QUERY_KEY })
        },
    })

    const resetMutation = useMutation({
        mutation: async () => {
            const resetHttp = useHttp<Record<string, never>, SettingsResetResponse>()
            const response = await resetHttp.post(SETTINGS_RESET_URL)
            if (!response?.data) throw new Error('Failed to reset settings')
            return response.data.general
        },
        onSuccess: defaults => {
            queryCache.setQueryData(GENERAL_SETTINGS_QUERY_KEY, defaults)
            queryCache.invalidateQueries({ key: SETTINGS_SUMMARY_QUERY_KEY })
        },
    })

    async function exportSettings(): Promise<SettingsExportPayload> {
        const response = await exportHttp.get(SETTINGS_EXPORT_URL)
        if (!response?.data) throw new Error('Failed to export settings')
        return response.data
    }

    return {
        settings,
        isLoading: query.isLoading,
        refetch: query.refetch,
        save: saveMutation.mutateAsync,
        saving: saveMutation.isLoading,
        exportSettings,
        importSettings: importMutation.mutateAsync,
        importing: importMutation.isLoading,
        resetSettings: resetMutation.mutateAsync,
        resetting: resetMutation.isLoading,
    }
}
