import { useQueryCache } from '@pinia/colada'
import Pusher from 'pusher-js'
import { onScopeDispose } from 'vue'
import { sidebarSocketConnected } from '@/composables/sidebarSocketStatus'
import { AGENT_QUESTIONS_QUERY_KEY } from '@/queries/agentQuestionsQuery'
import { AGENT_SUMMARIES_QUERY_KEY } from '@/queries/agentSummariesQuery'
import { ENGINEERING_MANAGER_QUERY_KEY } from '@/queries/engineeringManagerQuery'

export const SIDEBAR_CHANGED_EVENT = 'changed'
const REVERB_APP_KEY = 'local'
const COALESCE_MS = 250

export type SidebarScope = 'agents' | 'inbox' | 'engineering-manager'

export const sidebarChannel = (scope: SidebarScope) => `sidebar-${scope}`

const SCOPE_KEYS: Record<SidebarScope, readonly (readonly string[])[]> = {
    agents: [AGENT_SUMMARIES_QUERY_KEY, ['agents']],
    inbox: [AGENT_QUESTIONS_QUERY_KEY],
    'engineering-manager': [ENGINEERING_MANAGER_QUERY_KEY],
}

const ALL_SCOPES = Object.keys(SCOPE_KEYS) as SidebarScope[]

function createPusher() {
    const secure = location.protocol === 'https:'
    const port = location.port ? Number(location.port) : secure ? 443 : 80
    return new Pusher(REVERB_APP_KEY, {
        cluster: 'mt1',
        wsHost: location.hostname,
        wsPort: port,
        wssPort: port,
        forceTLS: secure,
        enabledTransports: ['ws', 'wss'],
        disableStats: true,
    })
}

/**
 * Keeps the sidebar's queries fresh from server pushes instead of polling, over one
 * connection with a channel per scope: each
 * `changed` event on a scope's channel invalidates only that scope's queries, and a
 * reconnect invalidates all of them to recover anything missed while offline.
 */
export function useSidebarSocket() {
    const queryCache = useQueryCache()
    const pendingScopes = new Set<SidebarScope>()
    let flushTimer: ReturnType<typeof setTimeout> | undefined
    let hasConnectedBefore = false

    function invalidate(scopes: Iterable<SidebarScope>) {
        for (const scope of scopes) {
            for (const key of SCOPE_KEYS[scope]) queryCache.invalidateQueries({ key: [...key] })
        }
    }

    function flush() {
        flushTimer = undefined
        const scopes = [...pendingScopes]
        pendingScopes.clear()
        invalidate(scopes)
    }

    function schedule(scope: SidebarScope) {
        pendingScopes.add(scope)
        flushTimer ??= setTimeout(flush, COALESCE_MS)
    }

    const pusher = createPusher()
    pusher.connection.bind('connected', () => {
        sidebarSocketConnected.value = true
        if (hasConnectedBefore) invalidate(ALL_SCOPES)
        hasConnectedBefore = true
    })
    pusher.connection.bind('disconnected', () => { sidebarSocketConnected.value = false })
    pusher.connection.bind('unavailable', () => { sidebarSocketConnected.value = false })
    pusher.connection.bind('failed', () => { sidebarSocketConnected.value = false })
    for (const scope of ALL_SCOPES) {
        pusher.subscribe(sidebarChannel(scope)).bind(SIDEBAR_CHANGED_EVENT, () => schedule(scope))
    }

    onScopeDispose(() => {
        clearTimeout(flushTimer)
        pusher.disconnect()
        sidebarSocketConnected.value = false
    })
}
