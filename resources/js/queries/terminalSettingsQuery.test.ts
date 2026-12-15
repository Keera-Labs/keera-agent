// @vitest-environment happy-dom
import { http } from '@inertiajs/vue3'
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent } from 'vue'
import {
    DEFAULT_TERMINAL_SETTINGS,
    TERMINAL_SETTINGS_URL,
    useTerminalSettings,
} from './terminalSettingsQuery'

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
        const merged = { ...DEFAULT_TERMINAL_SETTINGS, ...parsed }
        return jsonResponse({ data: { id: 'terminal', type: 'terminal_settings', attributes: merged } })
    })
    http.setClient({ request: requestMock })
})

afterEach(() => {
    wrapper?.unmount()
    wrapper = undefined
    http.setClient(originalClient)
})

describe('useTerminalSettings', () => {
    it('fetches and updates terminal settings with real useHttp', async () => {
        let api!: ReturnType<typeof useTerminalSettings>
        const Host = defineComponent({
            setup() {
                api = useTerminalSettings()
                return () => null
            },
        })
        wrapper = mount(Host, {
            global: { plugins: [createPinia(), PiniaColada] },
        })
        await flushPromises()

        expect(api.settings.value?.default_shell).toBe('zsh')

        await api.update.mutateAsync({
            default_shell: 'custom',
            custom_shell_path: '/opt/homebrew/bin/nu',
            custom_shell_args: ['--login'],
            track_commands: false,
            external_terminal: 'warp',
            env: [{ key: 'UV_CACHE_DIR', value: '~/.cache/uv' }],
        })

        const patchCall = requestMock.mock.calls.find(([req]) => req.method === 'patch')?.[0]
        expect(patchCall).toMatchObject({
            method: 'patch',
            url: TERMINAL_SETTINGS_URL,
        })
        expect(JSON.parse(patchCall.data)).toEqual({
            default_shell: 'custom',
            custom_shell_path: '/opt/homebrew/bin/nu',
            custom_shell_args: ['--login'],
            track_commands: false,
            external_terminal: 'warp',
            env: [{ key: 'UV_CACHE_DIR', value: '~/.cache/uv' }],
        })
        expect(api.settings.value?.default_shell).toBe('custom')
        expect(api.settings.value?.external_terminal).toBe('warp')
    })

    it('surfaces the server error message when PATCH returns 422', async () => {
        requestMock.mockImplementation(async (req: { method: string }) => {
            if (req.method === 'patch') {
                return jsonResponse(
                    {
                        error: 'custom_shell_path is required.',
                        errors: { custom_shell_path: 'custom_shell_path is required.' },
                    },
                    422,
                )
            }
            return jsonResponse({
                data: { id: 'terminal', type: 'terminal_settings', attributes: DEFAULT_TERMINAL_SETTINGS },
            })
        })

        let api!: ReturnType<typeof useTerminalSettings>
        const Host = defineComponent({
            setup() {
                api = useTerminalSettings()
                return () => null
            },
        })
        wrapper = mount(Host, {
            global: { plugins: [createPinia(), PiniaColada] },
        })
        await flushPromises()

        await expect(
            api.update.mutateAsync({ default_shell: 'custom', custom_shell_path: '' }),
        ).rejects.toThrow('custom_shell_path is required.')
    })

    it('surfaces the server error message when PATCH returns 409', async () => {
        requestMock.mockImplementation(async (req: { method: string }) => {
            if (req.method === 'patch') {
                return jsonResponse({ error: 'Terminal settings conflict.' }, 409)
            }
            return jsonResponse({
                data: { id: 'terminal', type: 'terminal_settings', attributes: DEFAULT_TERMINAL_SETTINGS },
            })
        })

        let api!: ReturnType<typeof useTerminalSettings>
        const Host = defineComponent({
            setup() {
                api = useTerminalSettings()
                return () => null
            },
        })
        wrapper = mount(Host, {
            global: { plugins: [createPinia(), PiniaColada] },
        })
        await flushPromises()

        await expect(api.update.mutateAsync({ track_commands: false })).rejects.toThrow(
            'Terminal settings conflict.',
        )
    })
})
