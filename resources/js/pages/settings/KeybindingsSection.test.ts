// @vitest-environment happy-dom
import { http } from '@inertiajs/vue3'
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ALL_KEYBINDING_ACTIONS } from '@/keybindings/catalog'
import { findSection } from '@/pages/settings/registry'
import { useKeybindingsStore } from '@/stores/keybindingsStore'
import { useSettingsFormStore } from '@/stores/settingsFormStore'
import KeybindingsSection from './KeybindingsSection.vue'

const requestMock = vi.fn()
const originalClient = http.getClient()
let wrapper: VueWrapper | undefined

function jsonResponse(body: unknown, status = 200) {
    return { status, data: JSON.stringify(body), headers: {} }
}

function mountSection() {
    const pinia = createPinia()
    wrapper = mount(KeybindingsSection, {
        attachTo: document.body,
        global: { plugins: [pinia, PiniaColada] },
        props: {
            scope: 'global',
            project: null,
            section: findSection('global', 'keybindings'),
        },
    })
    return {
        w: wrapper,
        formStore: useSettingsFormStore(),
        keybindingsStore: useKeybindingsStore(),
    }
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

describe('KeybindingsSection', () => {
    it('renders all 4 groups and 24 actions and hydrates without stale dirty state', async () => {
        const { w, formStore } = mountSection()
        await flushPromises()

        expect(w.find('[data-testid="keybindings-group-general"]').exists()).toBe(true)
        expect(w.find('[data-testid="keybindings-group-agents"]').exists()).toBe(true)
        expect(w.find('[data-testid="keybindings-group-right-panel"]').exists()).toBe(true)
        expect(w.find('[data-testid="keybindings-group-diff"]').exists()).toBe(true)
        expect(w.findAll('[data-testid^="keybinding-row-"]')).toHaveLength(ALL_KEYBINDING_ACTIONS.length)
        expect(ALL_KEYBINDING_ACTIONS).toHaveLength(24)
        expect(w.get('[data-testid="keybinding-row-term"]').attributes('data-changed')).toBe('true')
        expect(w.find('[data-testid="keybinding-reset-term"]').exists()).toBe(true)
        expect(formStore.dirty).toBe(false)
    })

    it('filters by All/Changed and search query', async () => {
        const { w } = mountSection()
        await flushPromises()

        await w.get('[data-testid="keybindings-filter-changed"]').trigger('click')
        expect(w.findAll('[data-testid^="keybinding-row-"]')).toHaveLength(1)
        expect(w.find('[data-testid="keybinding-row-term"]').exists()).toBe(true)

        await w.get('[data-testid="keybindings-filter-all"]').trigger('click')
        await w.get('[data-testid="keybindings-search"]').setValue('worktrees')
        expect(w.findAll('[data-testid^="keybinding-row-"]')).toHaveLength(1)
        expect(w.find('[data-testid="keybinding-row-wt"]').exists()).toBe(true)

        await w.get('[data-testid="keybindings-search"]').setValue('no-such-action-xyz')
        expect(w.find('[data-testid="keybindings-empty"]').text()).toBe('No shortcuts match.')
    })

    it('records a shortcut, cancels with Escape, detects conflicts, and resets', async () => {
        const { w, formStore, keybindingsStore } = mountSection()
        await flushPromises()

        await w.get('[data-testid="keybinding-trigger-files"]').trigger('click')
        expect(keybindingsStore.recording).toBe(true)

        const recorder = w.get('[data-testid="keybinding-recorder-files"]')
        const escEvent = new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true })
        recorder.element.dispatchEvent(escEvent)
        await flushPromises()

        expect(escEvent.defaultPrevented).toBe(true)
        expect(keybindingsStore.recording).toBe(false)
        expect(w.find('[data-testid="keybinding-recorder-files"]').exists()).toBe(false)
        expect(formStore.dirty).toBe(false)

        await w.get('[data-testid="keybinding-trigger-files"]').trigger('click')
        await w.get('[data-testid="keybinding-recorder-files"]').trigger('keydown', {
            key: 'k',
            metaKey: true,
        })

        expect(w.get('[data-testid="keybinding-row-files"]').attributes('data-changed')).toBe('true')
        expect(w.get('[data-testid="keybinding-conflict-files"]').text()).toContain(
            'Also used by Command palette',
        )
        expect(w.get('[data-testid="keybinding-conflict-palette"]').text()).toContain(
            'Also used by Go to file',
        )
        expect(formStore.dirty).toBe(true)

        await w.get('[data-testid="keybinding-reset-files"]').trigger('click')
        expect(w.find('[data-testid="keybinding-conflict-files"]').exists()).toBe(false)
        expect(formStore.dirty).toBe(false)
    })

    it('saves overrides via SettingsFormStore and surfaces 422 errors', async () => {
        const { w, formStore } = mountSection()
        await flushPromises()

        await w.get('[data-testid="keybinding-trigger-files"]').trigger('click')
        await w.get('[data-testid="keybinding-recorder-files"]').trigger('keydown', {
            key: 'o',
            metaKey: true,
            altKey: true,
        })
        expect(formStore.dirty).toBe(true)

        await formStore.saveAll()
        await flushPromises()

        expect(formStore.dirty).toBe(false)
        expect(formStore.error).toBe('')

        requestMock.mockImplementationOnce(async () =>
            jsonResponse(
                {
                    error: 'Invalid keybinding value.',
                    errors: { error: 'Invalid keybinding value.' },
                },
                422,
            ),
        )

        await w.get('[data-testid="keybinding-reset-files"]').trigger('click')
        await formStore.saveAll()
        await flushPromises()

        expect(formStore.saveState).toBe('error')
        expect(formStore.error).toBe('Invalid keybinding value.')
    })

    it('renders all 24 default actions when global_settings has no keybindings overrides', async () => {
        requestMock.mockImplementationOnce(async () => jsonResponse({ data: { overrides: {} } }))

        const { w, formStore } = mountSection()
        await flushPromises()

        expect(w.findAll('[data-testid^="keybinding-row-"]')).toHaveLength(24)
        expect(w.findAll('[data-changed="true"]')).toHaveLength(0)
        expect(formStore.dirty).toBe(false)
    })
})
