import { useHttp } from '@inertiajs/vue3'
import { useQuery } from '@pinia/colada'
import { errorMessage, throwValidationError } from '@/utils/http'

export const REMOTE_CONTROL_URL = '/api/settings/remote-control'
export const REMOTE_CONTROL_QUERY_KEY = ['settings', 'remote-control']

export interface RemoteControlSetting {
    enabled: boolean
    /** The Claude config file it is saved in; follows CLAUDE_CONFIG_DIR. */
    path: string
}

type RemoteControlDocument = { data: { attributes: RemoteControlSetting } }

const failWithMessage = (fallback: string) => (error: unknown): never => {
    throw new Error(errorMessage(error, fallback), { cause: error })
}

function fetchRemoteControl(): Promise<RemoteControlSetting> {
    return useHttp<Record<string, never>, RemoteControlDocument>()
        .get(REMOTE_CONTROL_URL)
        .then(json => json.data.attributes, failWithMessage('Could not read the Remote Control setting'))
}

export function saveRemoteControl(enabled: boolean): Promise<RemoteControlSetting> {
    return useHttp<{ enabled: boolean }, RemoteControlDocument>({ enabled })
        .patch(REMOTE_CONTROL_URL, { onError: throwValidationError })
        .then(json => json.data.attributes, failWithMessage('Could not save the Remote Control setting'))
}

/** Claude Code's `remoteControlAtStartup`, read from the Claude config file. */
export function useRemoteControlSetting() {
    return useQuery({ key: REMOTE_CONTROL_QUERY_KEY, query: fetchRemoteControl })
}
