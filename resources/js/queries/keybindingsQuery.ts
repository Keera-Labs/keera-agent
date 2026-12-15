import { useHttp } from '@inertiajs/vue3'
import { useMutation, useQuery, useQueryCache } from '@pinia/colada'
import { computed } from 'vue'
import { canonicalizeOverrides, sanitizeOverrides } from '@/keybindings/catalog'
import { useKeybindingsStore } from '@/stores/keybindingsStore'

export const KEYBINDINGS_QUERY_KEY = ['settings', 'keybindings'] as const
export const KEYBINDINGS_API_URL = '/api/settings/keybindings'

export interface KeybindingsResponse {
    data?: {
        overrides?: Record<string, string>
    }
    overrides?: Record<string, string>
}

export interface KeybindingsUpdatePayload {
    overrides: Record<string, string>
}

function normalizeOverrides(payload: KeybindingsResponse | null | undefined): Record<string, string> {
    const raw = payload?.data?.overrides ?? payload?.overrides ?? {}
    return canonicalizeOverrides(sanitizeOverrides(raw))
}

function extractMessageFromObject(record: Record<string, unknown>): string | null {
    if (typeof record.error === 'string' && record.error.trim()) return record.error
    const errors = record.errors
    if (errors && typeof errors === 'object') {
        for (const value of Object.values(errors as Record<string, unknown>)) {
            if (typeof value === 'string' && value.trim()) return value
            if (Array.isArray(value) && typeof value[0] === 'string' && value[0].trim()) {
                return value[0]
            }
        }
    }
    if (Array.isArray(record.detail) && record.detail.length > 0) {
        const first = record.detail[0] as Record<string, unknown> | undefined
        if (typeof first?.msg === 'string' && first.msg.trim()) return first.msg
    }
    if (typeof record.detail === 'string' && record.detail.trim()) return record.detail
    return null
}

export function extractServerError(err: unknown): string | null {
    if (!err || typeof err !== 'object') return null
    const record = err as Record<string, unknown>
    const direct = extractMessageFromObject(record)
    if (direct) return direct
    const response = record.response as Record<string, unknown> | undefined
    const rawData = response?.data
    if (typeof rawData === 'string') {
        try {
            const parsed = JSON.parse(rawData) as Record<string, unknown>
            return extractMessageFromObject(parsed)
        } catch {
            return null
        }
    }
    if (rawData && typeof rawData === 'object') {
        return extractMessageFromObject(rawData as Record<string, unknown>)
    }
    return null
}

export function useKeybindingsQuery() {
    const queryCache = useQueryCache()
    const keybindingsStore = useKeybindingsStore()
    const fetchRequest = useHttp<Record<string, never>, KeybindingsResponse>()
    const updateRequest = useHttp<KeybindingsUpdatePayload, KeybindingsResponse>({
        overrides: {},
    })

    const query = useQuery({
        key: KEYBINDINGS_QUERY_KEY,
        query: async () => {
            const response = await fetchRequest.get(KEYBINDINGS_API_URL)
            const overrides = normalizeOverrides(response)
            keybindingsStore.setOverrides(overrides)
            return overrides
        },
        staleTime: 1000 * 30,
    })

    const update = useMutation({
        mutation: async (overrides: Record<string, string>) => {
            const payload: KeybindingsUpdatePayload = {
                overrides: canonicalizeOverrides(overrides),
            }
            Object.assign(updateRequest, payload)
            try {
                const response = await updateRequest.transform(() => payload).patch(KEYBINDINGS_API_URL, {
                    onError: errors => {
                        const message = extractServerError(errors) ?? 'Failed to save keybindings'
                        throw new Error(message, { cause: errors })
                    },
                })
                return normalizeOverrides(response)
            } catch (err) {
                const message = extractServerError(err)
                if (message) throw new Error(message, { cause: err })
                throw err
            }
        },
        onSuccess: saved => {
            keybindingsStore.setOverrides(saved)
            queryCache.setQueryData(KEYBINDINGS_QUERY_KEY, saved)
        },
    })

    const overrides = computed<Record<string, string>>(() => query.data.value ?? keybindingsStore.overrides)

    return {
        overrides,
        isLoading: query.isLoading,
        refetch: query.refetch,
        update,
    }
}
