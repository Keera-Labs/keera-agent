import { useHttp } from '@inertiajs/vue3'
import { useQuery } from '@pinia/colada'
import { extractHttpError as extractError } from '@/utils/httpError'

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
