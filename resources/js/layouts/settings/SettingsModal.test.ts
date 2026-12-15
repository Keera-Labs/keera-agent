// @vitest-environment happy-dom
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { reactive, ref } from 'vue'
import { useAppLayoutStore } from '@/stores/appLayoutStore'
import { useSettingsFormStore } from '@/stores/settingsFormStore'
import SettingsModal from './SettingsModal.vue'

const visitMock = vi.fn()
const httpGetMock = vi.fn()
const httpPostMock = vi.fn()

const pageState = reactive({
    component: 'Home',
    url: '/',
    props: {
        projects: [
            {
                id: 1,
                name: 'Salut AI',
                slug: 'salut-ai',
                path: '~/code/salut-ai',
                language: 'Python',
                workspace_id: null,
            },
            {
                id: 2,
                name: 'Keera Agent',
                slug: 'keera-agent',
                path: '~/code/keera-agent',
                language: 'Python',
                workspace_id: null,
            },
        ],
        global_settings: {
            providers: [],
            max_agents_per_project: 10,
        },
    },
})

vi.mock('@inertiajs/vue3', () => ({
    usePage: () => pageState,
    router: {
        visit: (...args: unknown[]) => visitMock(...args),
        reload: vi.fn(),
    },
    useHttp: (initial: Record<string, unknown> = {}) => {
        const instance: Record<string, unknown> = {
            ...initial,
            get: (url: string, opts?: unknown) => httpGetMock(url, opts),
            post: (url: string, opts?: unknown) => httpPostMock(url, { ...instance }, opts),
        }
        return instance
    },
}))

const stubs = {
    ProvidersTab: { template: '<div data-testid="stub-providers" />' },
    LegacyAgentsSection: { template: '<div data-testid="stub-agents" />' },
    LegacyEditorSection: { template: '<div data-testid="stub-editor" />' },
    PluginsTab: { template: '<div data-testid="stub-plugins" />' },
    ProjectCommandsSection: { template: '<div data-testid="stub-commands" />' },
}

let wrapper: VueWrapper | undefined

async function openModal(section?: string, projectSlug: string | null = null) {
    const pinia = createPinia()
    const layout = useAppLayoutStore(pinia)
    layout.openSettings(section, projectSlug)
    wrapper = mount(SettingsModal, {
        attachTo: document.body,
        global: { plugins: [pinia, PiniaColada], stubs },
    })
    await flushPromises()
    return { wrapper, pinia, layout }
}

beforeEach(() => {
    visitMock.mockReset()
    httpGetMock.mockReset()
    httpPostMock.mockReset()
    pageState.component = 'Home'
    pageState.url = '/'
    httpGetMock.mockImplementation((url: string) => {
        if (url === '/api/settings/summary') {
            return Promise.resolve({
                data: {
                    projects: [
                        {
                            project_id: 1,
                            slug: 'salut-ai',
                            custom_count: 3,
                            sections: { general: 1, commands: 0, plugins: 0, agents: 2, mcp: 0, workflow: 0 },
                        },
                        {
                            project_id: 2,
                            slug: 'keera-agent',
                            custom_count: 0,
                            sections: { general: 0, commands: 0, plugins: 0, agents: 0, mcp: 0, workflow: 0 },
                        },
                    ],
                },
            })
        }
        if (url.startsWith('/api/validate-path')) {
            return Promise.resolve({
                exists: true,
                expanded: '/Users/dev/code/billing-api',
                is_git: true,
                branch: 'main',
                remote: 'github.com/acme/billing-api',
            })
        }
        return Promise.resolve({})
    })
    vi.stubGlobal(
        'fetch',
        vi.fn(() => Promise.resolve({ ok: true, json: () => Promise.resolve(pageState.props.projects) })),
    )
})

afterEach(() => {
    wrapper?.unmount()
    wrapper = undefined
    vi.unstubAllGlobals()
})

describe('SettingsModal', () => {
    it('renders the dialog with global groups and defaults to AI Models', async () => {
        const { wrapper: w } = await openModal()

        expect(w.find('[role="dialog"]').exists()).toBe(true)
        expect(w.find('[data-testid="settings-nav-group-ai"]').text()).toContain('AI')
        expect(w.find('[data-testid="settings-nav-group-app"]').text()).toContain('App')
        expect(w.find('[data-section="models"]').attributes('aria-current')).toBe('page')
        expect(w.find('[data-testid="stub-providers"]').exists()).toBe(true)
    })

    it('opens directly to a project section and shows per-section custom counts', async () => {
        const { wrapper: w } = await openModal('commands', 'salut-ai')

        expect(w.find('[data-testid="settings-nav-group-project"]').text()).toContain('Project')
        expect(w.find('[data-section="commands"]').attributes('aria-current')).toBe('page')
        expect(w.find('[data-testid="stub-commands"]').exists()).toBe(true)
        expect(w.find('[data-testid="settings-nav-custom-agents"]').text()).toBe('2 custom')
    })

    it('switches scope via the ScopeSwitcher without navigating away', async () => {
        const { wrapper: w, layout } = await openModal()

        await w.find('[data-testid="settings-scope-trigger"]').trigger('click')
        expect(w.find('[data-testid="scope-custom-count-salut-ai"]').text()).toBe('3 custom')
        expect(w.find('[data-testid="scope-custom-count-keera-agent"]').exists()).toBe(false)

        await w.find('[data-testid="scope-option-salut-ai"]').trigger('click')
        await flushPromises()

        expect(layout.settingsProjectSlug).toBe('salut-ai')
        expect(layout.settingsSection).toBe('general')
        expect(visitMock).not.toHaveBeenCalled()
    })

    it('closes on Escape and backdrop click when there are no unsaved changes', async () => {
        const { layout } = await openModal()
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', cancelable: true }))
        expect(layout.settingsSection).toBeNull()

        wrapper?.unmount()
        const second = await openModal()
        await second.wrapper.find('[data-testid="settings-backdrop"]').trigger('click')
        expect(second.layout.settingsSection).toBeNull()
    })

    it('guards closing with an unsaved-changes prompt in the footer bar', async () => {
        const { wrapper: w, pinia, layout } = await openModal()
        const formStore = useSettingsFormStore(pinia)
        const isDirty = ref(true)
        const save = vi.fn(() => { isDirty.value = false })
        const discard = vi.fn(() => { isDirty.value = false })
        formStore.register({
            id: 'custom-section',
            dirty: () => isDirty.value,
            save,
            discard,
        })
        await flushPromises()

        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', cancelable: true }))
        await flushPromises()

        expect(layout.settingsSection).toBe('models')
        expect(w.find('[data-testid="settings-unsaved-warning"]').exists()).toBe(true)

        await w.find('[data-testid="settings-keep-editing"]').trigger('click')
        expect(w.find('[data-testid="settings-unsaved-warning"]').exists()).toBe(false)
        expect(layout.settingsSection).toBe('models')

        await w.find('[data-testid="settings-backdrop"]').trigger('click')
        await flushPromises()
        expect(w.find('[data-testid="settings-unsaved-warning"]').exists()).toBe(true)

        await w.find('[data-testid="settings-discard-close"]').trigger('click')
        expect(discard).toHaveBeenCalledTimes(1)
        expect(layout.settingsSection).toBeNull()
    })

    it('saves and closes when clicking Save & close in the unsaved-changes prompt', async () => {
        const { wrapper: w, pinia, layout } = await openModal()
        const formStore = useSettingsFormStore(pinia)
        const isDirty = ref(true)
        const save = vi.fn(() => { isDirty.value = false })
        formStore.register({
            id: 'custom-section',
            dirty: () => isDirty.value,
            save,
            discard: vi.fn(),
        })
        await flushPromises()

        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', cancelable: true }))
        await flushPromises()
        await w.find('[data-testid="settings-save-close"]').trigger('click')
        await flushPromises()

        expect(save).toHaveBeenCalledTimes(1)
        expect(layout.settingsSection).toBeNull()
    })

    it('ignores Escape inside an input, textarea, or nested dialog', async () => {
        const { wrapper: w, layout } = await openModal('add-project')

        const folderInput = w.find('[data-testid="add-project-folder"]').element
        folderInput.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }))
        expect(layout.settingsSection).toBe('add-project')

        const textarea = document.createElement('textarea')
        document.body.appendChild(textarea)
        textarea.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }))
        expect(layout.settingsSection).toBe('add-project')
        textarea.remove()

        const nestedDialog = document.createElement('div')
        nestedDialog.setAttribute('role', 'dialog')
        document.body.appendChild(nestedDialog)
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', cancelable: true }))
        expect(layout.settingsSection).toBe('add-project')
        nestedDialog.remove()
    })

    it('opens SettingsModal via Cmd+, shortcut in appLayoutStore', async () => {
        const { layout } = await openModal()
        layout.closeSettings()
        expect(layout.settingsSection).toBeNull()

        window.dispatchEvent(new KeyboardEvent('keydown', { key: ',', metaKey: true, cancelable: true }))
        expect(layout.settingsSection).toBe('models')
    })

    it('opens AddProjectSection inside the modal and switches scope on creation', async () => {
        httpPostMock.mockResolvedValueOnce({
            id: 3,
            name: 'Billing API',
            slug: 'billing-api',
            path: '~/code/billing-api',
            language: 'Other',
            workspace_id: null,
        })

        const { wrapper: w, layout } = await openModal('add-project')
        await w.find('[data-testid="add-project-folder"]').setValue('~/code/billing-api')
        await w.find('[data-testid="add-project-name"]').setValue('Billing API')
        await w.find('form').trigger('submit')
        await flushPromises()

        expect(layout.settingsProjectSlug).toBe('billing-api')
        expect(layout.settingsSection).toBe('general')
    })
})
