// @vitest-environment happy-dom
import { http } from '@inertiajs/vue3'
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent } from 'vue'
import { useKeybindingsStore } from '@/stores/keybindingsStore'
import { useKeybindingsQuery } from './keybindingsQuery'

const requestMock = vi.fn()
const originalClient = http.getClient()
let wrapper: VueWrapper | undefined

function jsonResponse(body: unknown, status = 200) {
    return { status, data: JSON.stringify(body), headers: {} }
}

beforeEach(() => {
    requestMock.mockReset()
    requestMock.mockImplementation(async (req: { method: string; data?: string }) => {
        if (req.method === 'patch' && typeof req.data === 'string') {
            const parsed = JSON.parse(req.data) as { overrides?: Record<string, string> }
            return jsonResponse({ data: { overrides: parsed.overrides ?? {} } })
        }
        return jsonResponse({ data: { overrides: { term: '⌃ ⇧ `' } } })
    })
    http.setClient({ request: requestMock })
})

afterEach(() => {
    wrapper?.unmount()
    wrapper = undefined
    http.setClient(originalClient)
})

describe('useKeybindingsQuery', () => {
    it('loads overrides and serializes PATCH payload with real useHttp', async () => {
        let api!: ReturnType<typeof useKeybindingsQuery>
        let store!: ReturnType<typeof useKeybindingsStore>
        const Host = defineComponent({
            setup() {
                api = useKeybindingsQuery()
                store = useKeybindingsStore()
                return () => null
            },
        })
        wrapper = mount(Host, {
            global: { plugins: [createPinia(), PiniaColada] },
        })
        await flushPromises()

        expect(api.overrides.value).toEqual({ term: '⌃ ⇧ `' })
        expect(store.effectiveBinding('term')).toBe('⌃ ⇧ `')

        await api.update.mutateAsync({ term: '⌃ ⇧ `', files: '⌘ O', palette: '⌘ K' })

        const patchCall = requestMock.mock.calls.find(([req]) => req.method === 'patch')?.[0]
        expect(patchCall).toMatchObject({
            method: 'patch',
            url: '/api/settings/keybindings',
        })
        expect(JSON.parse(patchCall.data)).toEqual({
            overrides: { files: '⌘ O', term: '⌃ ⇧ `' },
        })
        expect(store.effectiveBinding('files')).toBe('⌘ O')
    })

    it('surfaces the server error message when PATCH returns 422', async () => {
        requestMock.mockImplementation(async (req: { method: string }) => {
            if (req.method === 'patch') {
                return jsonResponse(
                    {
                        error: "Invalid keybinding 'Ctrl+K' for action 'palette'.",
                        errors: { error: "Invalid keybinding 'Ctrl+K' for action 'palette'." },
                    },
                    422,
                )
            }
            return jsonResponse({ data: { overrides: {} } })
        })

        let api!: ReturnType<typeof useKeybindingsQuery>
        const Host = defineComponent({
            setup() {
                api = useKeybindingsQuery()
                return () => null
            },
        })
        wrapper = mount(Host, {
            global: { plugins: [createPinia(), PiniaColada] },
        })
        await flushPromises()

        await expect(api.update.mutateAsync({ palette: 'Ctrl+K' })).rejects.toThrow(
            "Invalid keybinding 'Ctrl+K' for action 'palette'.",
        )
    })

    it('surfaces 409 error payload from PATCH', async () => {
        requestMock.mockImplementation(async (req: { method: string }) => {
            if (req.method === 'patch') {
                return jsonResponse({ error: 'Keybinding conflict rejected.' }, 409)
            }
            return jsonResponse({ data: { overrides: {} } })
        })

        let api!: ReturnType<typeof useKeybindingsQuery>
        const Host = defineComponent({
            setup() {
                api = useKeybindingsQuery()
                return () => null
            },
        })
        wrapper = mount(Host, {
            global: { plugins: [createPinia(), PiniaColada] },
        })
        await flushPromises()

        await expect(api.update.mutateAsync({ files: '⌘ O' })).rejects.toThrow(
            'Keybinding conflict rejected.',
        )
    })
})
