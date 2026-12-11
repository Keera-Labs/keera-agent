// @vitest-environment happy-dom
import { PiniaColada, useQueryCache } from '@pinia/colada'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi, type MockInstance } from 'vitest'
import { createApp, effectScope, type EffectScope } from 'vue'
import { sidebarSocketConnected } from '@/composables/sidebarSocketStatus'
import { SIDEBAR_CHANGED_EVENT, sidebarChannel, useSidebarSocket, type SidebarScope } from './useSidebarSocket'

const pusher = vi.hoisted(() => ({
    connectionHandlers: {} as Record<string, () => void>,
    channelHandlers: {} as Record<string, Record<string, () => void>>,
    subscribed: [] as string[],
    disconnect: vi.fn(),
}))

vi.mock('pusher-js', () => ({
    default: class {
        connection = { bind: (event: string, fn: () => void) => { pusher.connectionHandlers[event] = fn } }
        subscribe(name: string) {
            pusher.subscribed.push(name)
            const channel = { bind: (event: string, fn: () => void) => { (pusher.channelHandlers[name] ??= {})[event] = fn; return channel } }
            return channel
        }
        disconnect = pusher.disconnect
    },
}))

let scope: EffectScope
let invalidate: MockInstance

beforeEach(() => {
    vi.useFakeTimers()
    const pinia = createPinia()
    createApp({}).use(pinia).use(PiniaColada)
    setActivePinia(pinia)
    invalidate = vi.spyOn(useQueryCache(), 'invalidateQueries')
    scope = effectScope()
    scope.run(() => useSidebarSocket())
})

afterEach(() => {
    scope.stop()
    vi.useRealTimers()
    pusher.subscribed.length = 0
    pusher.channelHandlers = {}
})

const push = (scope: SidebarScope) => pusher.channelHandlers[sidebarChannel(scope)][SIDEBAR_CHANGED_EVENT]()
const invalidatedKeys = () => invalidate.mock.calls.map(call => (call[0] as { key: string[] }).key)

describe('useSidebarSocket', () => {
    it('subscribes to one channel per scope on a single connection and tracks its state', () => {
        expect(pusher.subscribed).toEqual(['sidebar-agents', 'sidebar-inbox', 'sidebar-engineering-manager'])
        expect(sidebarSocketConnected.value).toBe(false)
        pusher.connectionHandlers.connected()
        expect(sidebarSocketConnected.value).toBe(true)
        pusher.connectionHandlers.disconnected()
        expect(sidebarSocketConnected.value).toBe(false)
    })

    it('invalidates only the queries of the scope whose channel fired, coalescing bursts', () => {
        push('inbox')
        push('inbox')
        expect(invalidate).not.toHaveBeenCalled()

        vi.advanceTimersByTime(300)

        expect(invalidatedKeys()).toEqual([['agent-questions']])
    })

    it('refreshes agent summaries and agent lists for the agents scope', () => {
        push('agents')
        vi.advanceTimersByTime(300)

        expect(invalidatedKeys()).toEqual([['agent-summaries'], ['agents']])
    })

    it('resyncs every scope on reconnect but not on the first connection', () => {
        pusher.connectionHandlers.connected()
        expect(invalidate).not.toHaveBeenCalled()

        pusher.connectionHandlers.disconnected()
        pusher.connectionHandlers.connected()

        expect(invalidatedKeys()).toEqual([
            ['agent-summaries'],
            ['agents'],
            ['agent-questions'],
            ['engineering-manager'],
        ])
    })

    it('disconnects and clears the connected flag when its scope stops', () => {
        pusher.connectionHandlers.connected()
        scope.stop()

        expect(pusher.disconnect).toHaveBeenCalled()
        expect(sidebarSocketConnected.value).toBe(false)
    })
})
