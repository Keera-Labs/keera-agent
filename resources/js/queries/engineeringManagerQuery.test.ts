// @vitest-environment happy-dom
import { http } from '@inertiajs/vue3'
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent } from 'vue'
import { useEngineeringManager } from './engineeringManagerQuery'

const emAttributes = {
    id: 1,
    name: 'Engineering Manager',
    agent_type: 'engineering_manager',
    provider: 'claude',
    model: 'claude-sonnet-5',
    thinking_level: null,
    working_directory: '~/keera-engineering-manager',
    system_prompt: 'Initial prompt',
    status: 'idle',
    attention_kind: null,
    attention_prompt: null,
    dangerously_skip_permissions: true,
    has_session: false,
    session_id: null,
    is_live: false,
    updated_at: null,
}

const requestMock = vi.fn()
const originalClient = http.getClient()
let wrapper: VueWrapper | undefined

function jsonResponse(body: unknown, status = 200) {
    return { status, data: JSON.stringify(body), headers: {} }
}

beforeEach(() => {
    requestMock.mockReset()
    requestMock.mockImplementation(async (req: { method: string; data?: string }) => {
        const parsed = req.method === 'patch' && typeof req.data === 'string'
            ? (JSON.parse(req.data) as Record<string, unknown>)
            : {}
        const merged = { ...emAttributes, ...parsed }
        return jsonResponse({ data: { id: '1', type: 'engineering_manager', attributes: merged } })
    })
    http.setClient({ request: requestMock })
})

afterEach(() => {
    wrapper?.unmount()
    wrapper = undefined
    http.setClient(originalClient)
})

describe('useEngineeringManager', () => {
    it('serializes all update payload fields in the PATCH body with real useHttp', async () => {
        let api!: ReturnType<typeof useEngineeringManager>
        const Host = defineComponent({
            setup() {
                api = useEngineeringManager()
                return () => null
            },
        })
        wrapper = mount(Host, {
            global: { plugins: [createPinia(), PiniaColada] },
        })
        await flushPromises()

        await api.update.mutateAsync({
            working_directory: '/tmp/em-custom',
            system_prompt: 'Keep memories in MEMORY.md',
            provider: 'codex',
            model: 'gpt-5.6-luna',
            thinking_level: 'high',
            dangerously_skip_permissions: false,
            create_directory: true,
        })

        const patchCall = requestMock.mock.calls.find(([req]) => req.method === 'patch')?.[0]
        expect(patchCall).toMatchObject({
            method: 'patch',
            url: '/api/engineering-manager',
        })
        expect(JSON.parse(patchCall.data)).toEqual({
            working_directory: '/tmp/em-custom',
            system_prompt: 'Keep memories in MEMORY.md',
            provider: 'codex',
            model: 'gpt-5.6-luna',
            thinking_level: 'high',
            dangerously_skip_permissions: false,
            create_directory: true,
        })
        expect(api.engineeringManager.value?.working_directory).toBe('/tmp/em-custom')
        expect(api.engineeringManager.value?.system_prompt).toBe('Keep memories in MEMORY.md')
    })

    it('surfaces the server error message when PATCH returns 422', async () => {
        requestMock.mockImplementation(async (req: { method: string }) => {
            if (req.method === 'patch') {
                return jsonResponse(
                    {
                        error: 'Working directory must be an absolute path.',
                        errors: { error: 'Working directory must be an absolute path.' },
                    },
                    422,
                )
            }
            return jsonResponse({ data: { id: '1', type: 'engineering_manager', attributes: emAttributes } })
        })

        let api!: ReturnType<typeof useEngineeringManager>
        const Host = defineComponent({
            setup() {
                api = useEngineeringManager()
                return () => null
            },
        })
        wrapper = mount(Host, {
            global: { plugins: [createPinia(), PiniaColada] },
        })
        await flushPromises()

        await expect(
            api.update.mutateAsync({ working_directory: 'relative/path' }),
        ).rejects.toThrow('Working directory must be an absolute path.')
    })
})
