import { useHttp } from '@inertiajs/vue3'
import { useMutation, useQuery, useQueryCache } from '@pinia/colada'
import { extractServerError } from '@/utils/httpError'

export { extractServerError }
import { computed } from 'vue'

export const TERMINAL_SETTINGS_URL = '/api/settings/terminal'
export const TERMINAL_SETTINGS_QUERY_KEY = ['settings', 'terminal'] as const

export type DefaultShellOption = 'zsh' | 'bash' | 'fish' | 'custom'
export type ExternalTerminalOption = 'terminal' | 'iterm' | 'warp' | 'ghostty'

export interface TerminalProfile {
    id: string
    name: string
    glyph: string
    command: string
    args: string[]
}

export interface TerminalEnvVar {
    key: string
    value: string
}

export interface TerminalSettings {
    default_shell: DefaultShellOption
    custom_shell_path: string
    custom_shell_args: string[]
    track_commands: boolean
    default_profile: string
    profiles: TerminalProfile[]
    external_terminal: ExternalTerminalOption
    env: TerminalEnvVar[]
}

export type TerminalSettingsUpdatePayload = Partial<TerminalSettings>

type TerminalSettingsResponse = {
    data?: {
        id?: string
        type?: string
        attributes?: Record<string, unknown>
    }
} & Record<string, unknown>

export const DEFAULT_TERMINAL_SETTINGS: TerminalSettings = {
    default_shell: 'zsh',
    custom_shell_path: '',
    custom_shell_args: [],
    track_commands: true,
    default_profile: 'zsh',
    profiles: [
        { id: 'zsh', name: 'zsh', glyph: '%', command: '/bin/zsh', args: ['-l'] },
        { id: 'bash', name: 'bash', glyph: '$', command: '/bin/bash', args: ['-l'] },
        { id: 'fish', name: 'fish', glyph: '>', command: '/opt/homebrew/bin/fish', args: [] },
        {
            id: 'tmux',
            name: 'tmux (shared)',
            glyph: 't',
            command: 'tmux',
            args: ['new', '-A', '-s', 'keera'],
        },
    ],
    external_terminal: 'ghostty',
    env: [],
}

export function normalizeTerminalSettings(payload: TerminalSettingsResponse): TerminalSettings {
    const resource = payload?.data ?? payload
    const attr = (resource?.attributes ?? resource ?? {}) as Record<string, unknown>
    const rawProfiles = Array.isArray(attr.profiles) ? attr.profiles : DEFAULT_TERMINAL_SETTINGS.profiles
    const profiles: TerminalProfile[] = rawProfiles.map(entry => {
        const record = entry as Record<string, unknown>
        return {
            id: String(record.id ?? ''),
            name: String(record.name ?? ''),
            glyph: String(record.glyph ?? '$'),
            command: String(record.command ?? ''),
            args: Array.isArray(record.args) ? record.args.map(arg => String(arg)) : [],
        }
    })
    const rawEnv = Array.isArray(attr.env) ? attr.env : []
    const env: TerminalEnvVar[] = rawEnv.map(entry => {
        const record = entry as Record<string, unknown>
        return {
            key: String(record.key ?? ''),
            value: String(record.value ?? ''),
        }
    })
    return {
        default_shell: (attr.default_shell as DefaultShellOption) ?? DEFAULT_TERMINAL_SETTINGS.default_shell,
        custom_shell_path: String(attr.custom_shell_path ?? ''),
        custom_shell_args: Array.isArray(attr.custom_shell_args)
            ? attr.custom_shell_args.map(arg => String(arg))
            : [],
        track_commands: Boolean(attr.track_commands ?? DEFAULT_TERMINAL_SETTINGS.track_commands),
        default_profile: String(attr.default_profile ?? DEFAULT_TERMINAL_SETTINGS.default_profile),
        profiles,
        external_terminal:
            (attr.external_terminal as ExternalTerminalOption) ?? DEFAULT_TERMINAL_SETTINGS.external_terminal,
        env,
    }
}

export function useTerminalSettings() {
    const queryCache = useQueryCache()
    const fetchRequest = useHttp<Record<string, never>, TerminalSettingsResponse>()
    const updateRequest = useHttp<TerminalSettingsUpdatePayload, TerminalSettingsResponse>({
        default_shell: undefined,
        custom_shell_path: undefined,
        custom_shell_args: undefined,
        track_commands: undefined,
        default_profile: undefined,
        profiles: undefined,
        external_terminal: undefined,
        env: undefined,
    })

    const query = useQuery({
        key: TERMINAL_SETTINGS_QUERY_KEY,
        query: async () => {
            const response = await fetchRequest.get(TERMINAL_SETTINGS_URL)
            return normalizeTerminalSettings(response)
        },
        staleTime: 1000 * 30,
    })

    const update = useMutation({
        mutation: async (payload: TerminalSettingsUpdatePayload) => {
            Object.assign(updateRequest, payload)
            try {
                const response = await updateRequest
                    .transform(() => payload)
                    .patch(TERMINAL_SETTINGS_URL, {
                        onError: errors => {
                            const message =
                                extractServerError(errors) ?? 'Failed to save terminal settings'
                            throw new Error(message, { cause: errors })
                        },
                    })
                return normalizeTerminalSettings(response)
            } catch (err) {
                const message = extractServerError(err)
                if (message) throw new Error(message, { cause: err })
                throw err
            }
        },
        onSuccess: data => {
            queryCache.setQueryData(TERMINAL_SETTINGS_QUERY_KEY, data)
        },
    })

    const settings = computed(() => query.data.value ?? null)

    return {
        settings,
        isLoading: query.isLoading,
        refetch: query.refetch,
        update,
    }
}
