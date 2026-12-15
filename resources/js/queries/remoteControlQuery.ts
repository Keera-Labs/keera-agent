import { useHttp } from '@inertiajs/vue3'
import { useQuery } from '@pinia/colada'

export const REMOTE_CONTROL_URL = '/api/settings/remote-control'
export const REMOTE_CONTROL_QUERY_KEY = ['settings', 'remote-control']

export interface RemoteControlSetting {
    enabled: boolean
    path: string
}

interface RemoteControlResponse {
    data?: {
        attributes?: RemoteControlSetting
    }
    error?: string
}

function extractError(err: unknown, fallback: string): string {
    if (err instanceof Error && err.message) return err.message
    if (!err || typeof err !== 'object') return fallback
    const record = err as Record<string, unknown>
    if (typeof record.error === 'string' && record.error.trim()) return record.error
    const response = record.response as Record<string, unknown> | undefined
    const data = response?.data as Record<string, unknown> | undefined
    if (typeof data?.error === 'string' && data.error.trim()) return data.error
    return fallback
}

export async function saveRemoteControl(enabled: boolean): Promise<RemoteControlSetting> {
    const request = useHttp<{ enabled: boolean }, RemoteControlResponse>({ enabled })
    let errorMessage = ''
    try {
        const res = await request.patch(REMOTE_CONTROL_URL, {
            onError: errors => {
                errorMessage = extractError(errors, 'Could not save the Remote Control setting')
            },
        })
        if (errorMessage) throw new Error(errorMessage)
        const attributes = res?.data?.attributes
        if (!attributes) throw new Error('Could not save the Remote Control setting')
        return attributes
    } catch (err) {
        throw new Error(extractError(err, errorMessage || 'Could not save the Remote Control setting'))
    }
}

export function useRemoteControlSetting() {
    const request = useHttp<Record<string, never>, RemoteControlResponse>()

    return useQuery({
        key: REMOTE_CONTROL_QUERY_KEY,
        query: async () => {
            try {
                const res = await request.get(REMOTE_CONTROL_URL)
                const attributes = res?.data?.attributes
                if (!attributes) {
                    throw new Error(res?.error ?? 'Could not read the Remote Control setting')
                }
                return attributes
            } catch (err) {
                throw new Error(extractError(err, 'Could not read the Remote Control setting'))
            }
        },
    })
}
