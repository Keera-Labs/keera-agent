// @vitest-environment happy-dom
import { http } from '@inertiajs/vue3'
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { DEFAULT_TERMINAL_SETTINGS } from '@/queries/terminalSettingsQuery'
import { useSettingsFormStore } from '@/stores/settingsFormStore'
import { findSection } from './registry'
import TerminalSection from './TerminalSection.vue'

const requestMock = vi.fn()
const originalClient = http.getClient()
let wrapper: VueWrapper | undefined

function jsonResponse(body: unknown, status = 200) {
    return { status, data: JSON.stringify(body), headers: {} }
}

function mountSection() {
    const pinia = createPinia()
    wrapper = mount(TerminalSection, {
        props: {
            scope: 'global',
            project: null,
            section: findSection('global', 'terminal'),
        },
        global: {
            plugins: [pinia, PiniaColada],
        },
    })
    return { wrapper, formStore: useSettingsFormStore(pinia) }
}

beforeEach(() => {
    requestMock.mockReset()
    requestMock.mockImplementation(async (req: { method: string; data?: string }) => {
        const parsed = req.method === 'patch' && typeof req.data === 'string'
            ? (JSON.parse(req.data) as Record<string, unknown>)
            : {}
        return jsonResponse({
            data: {
                id: 'terminal',
                type: 'terminal_settings',
                attributes: { ...DEFAULT_TERMINAL_SETTINGS, ...parsed },
            },
        })
    })
    http.setClient({ request: requestMock })
})

afterEach(() => {
    wrapper?.unmount()
    wrapper = undefined
    http.setClient(originalClient)
})

describe('TerminalSection', () => {
    it('loads settings, edits fields, and persists via settingsFormStore', async () => {
        const { wrapper: w, formStore } = mountSection()
        await flushPromises()

        expect(formStore.dirty).toBe(false)
        expect(w.find('[data-testid="terminal-custom-shell-fields"]').exists()).toBe(false)

        await w.get('[data-testid="terminal-shell-custom"]').trigger('click')
        expect(w.find('[data-testid="terminal-custom-shell-fields"]').exists()).toBe(true)
        await w.get('[data-testid="terminal-custom-shell-path"]').setValue('/opt/homebrew/bin/nu')
        await w.get('[data-testid="terminal-custom-shell-args"]').setValue('--login')
        await w.get('[data-testid="terminal-track-commands"]').trigger('click')
        await w.get('[data-testid="terminal-external-iterm"]').trigger('click')

        await w.get('[data-testid="terminal-add-profile-button"]').trigger('click')
        await w.get('[data-testid="terminal-new-profile-name"]').setValue('Nushell')
        await w.get('[data-testid="terminal-new-profile-glyph"]').setValue('nu')
        await w.get('[data-testid="terminal-new-profile-command"]').setValue('/opt/homebrew/bin/nu')
        await w.get('[data-testid="terminal-new-profile-args"]').setValue('--login')
        await w.get('[data-testid="terminal-new-profile-submit"]').trigger('click')

        await w.get('[data-testid="terminal-add-env-button"]').trigger('click')
        await w.get('[data-testid="terminal-env-key-0"]').setValue('UV_CACHE_DIR')
        await w.get('[data-testid="terminal-env-value-0"]').setValue('~/.cache/uv')

        expect(formStore.dirty).toBe(true)

        await formStore.saveAll()
        await flushPromises()

        const patchCall = requestMock.mock.calls.find(([req]) => req.method === 'patch')?.[0]
        expect(patchCall).toBeTruthy()
        const body = JSON.parse(patchCall.data)
        expect(body.default_shell).toBe('custom')
        expect(body.custom_shell_path).toBe('/opt/homebrew/bin/nu')
        expect(body.custom_shell_args).toEqual(['--login'])
        expect(body.track_commands).toBe(false)
        expect(body.external_terminal).toBe('iterm')
        expect(body.profiles.some((p: { id: string }) => p.id === 'nushell')).toBe(true)
        expect(body.env).toEqual([{ key: 'UV_CACHE_DIR', value: '~/.cache/uv' }])
        expect(formStore.dirty).toBe(false)
    })

    it('discards unsaved changes cleanly', async () => {
        const { wrapper: w, formStore } = mountSection()
        await flushPromises()

        await w.get('[data-testid="terminal-profile-make-default-tmux"]').trigger('click')
        expect(formStore.dirty).toBe(true)
        expect(w.find('[data-testid="terminal-profile-default-badge-tmux"]').exists()).toBe(true)

        formStore.discardAll()
        await flushPromises()

        expect(formStore.dirty).toBe(false)
        expect(w.find('[data-testid="terminal-profile-default-badge-zsh"]').exists()).toBe(true)
    })

    it('surfaces 422 validation errors in the section and form store', async () => {
        requestMock.mockImplementation(async (req: { method: string }) => {
            if (req.method === 'patch') {
                return jsonResponse(
                    {
                        error: 'Environment variable name must match [A-Za-z_][A-Za-z0-9_]*.',
                        errors: { 'env.0.key': 'Environment variable name must match [A-Za-z_][A-Za-z0-9_]*.' },
                    },
                    422,
                )
            }
            return jsonResponse({
                data: { id: 'terminal', type: 'terminal_settings', attributes: DEFAULT_TERMINAL_SETTINGS },
            })
        })

        const { wrapper: w, formStore } = mountSection()
        await flushPromises()

        await w.get('[data-testid="terminal-add-env-button"]').trigger('click')
        await w.get('[data-testid="terminal-env-key-0"]').setValue('123BAD')
        await w.get('[data-testid="terminal-env-value-0"]').setValue('x')

        await formStore.saveAll()
        await flushPromises()

        expect(formStore.saveState).toBe('error')
        expect(formStore.error).toBe('Environment variable name must match [A-Za-z_][A-Za-z0-9_]*.')
        expect(w.get('[data-testid="terminal-settings-error"]').text()).toContain(
            'Environment variable name must match [A-Za-z_][A-Za-z0-9_]*.',
        )
        expect(formStore.dirty).toBe(true)
    })
})
