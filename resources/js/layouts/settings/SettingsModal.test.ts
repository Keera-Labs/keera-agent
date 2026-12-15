// @vitest-environment happy-dom
import { router } from '@inertiajs/vue3'
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { reactive, ref } from 'vue'
import { useAppearanceSettingsStore } from '@/stores/appearanceSettingsStore'
import { useAppLayoutStore } from '@/stores/appLayoutStore'
import { useEditorSettingsStore } from '@/stores/editorSettingsStore'
import { useSettingsFormStore } from '@/stores/settingsFormStore'
import SettingsModal from './SettingsModal.vue'

const httpGetMock = vi.fn()
const httpPostMock = vi.fn()
const httpPatchMock = vi.fn()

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
            {
                id: 7,
                name: 'acme-web',
                slug: 'acme-web',
                path: '~/code/acme-web',
                language: 'TypeScript',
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
        visit: vi.fn(),
        reload: vi.fn(),
    },
    useHttp: (initial: Record<string, unknown> = {}) => {
        const instance: Record<string, unknown> = {
            ...initial,
            get: (url: string, opts?: unknown) => httpGetMock(url, opts),
            post: (url: string, opts?: unknown) => httpPostMock(url, { ...instance }, opts),
            patch: (url: string, opts?: unknown) => httpPatchMock(url, { ...instance }, opts),
        }
        return instance
    },
}))

const stubs = {
    AiModelsSection: { template: '<div data-testid="stub-providers" />' },
    ProvidersTab: { template: '<div data-testid="stub-providers" />' },
    TemplatesTab: { template: '<div data-testid="stub-templates" />' },
    DefaultPermissionsTab: { template: '<div data-testid="stub-permissions" />' },
    PluginsTab: { template: '<div data-testid="stub-plugins" />' },
}

type Call = { method: string; body?: unknown }
let calls: Call[]
let savedEditor: Record<string, unknown>
let globalPatch: { status: number; body: Record<string, unknown> }
let remoteControl: { status: number; enabled: boolean; error?: string }
let appearance: { ui_font_size: number }
let projectCommands: Record<string, unknown>[]

function appearanceFetch(init?: RequestInit) {
    const method = init?.method ?? 'GET'
    if (method === 'PATCH') {
        appearance = JSON.parse(String(init?.body))
        calls.push({ method, body: appearance })
    }
    return Promise.resolve({ ok: true, json: () => Promise.resolve({ data: { attributes: appearance } }) })
}

function remoteControlFetch(init?: RequestInit) {
    const method = init?.method ?? 'GET'
    if (method === 'PATCH') {
        const body = JSON.parse(String(init?.body))
        calls.push({ method, body })
        if (remoteControl.status < 400) remoteControl.enabled = body.enabled
    }
    const { status, enabled, error } = remoteControl
    const json = status < 400 ? { data: { attributes: { enabled, path: '/custom/claude/.claude.json' } } } : { error }
    return Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(json) })
}

function commandsFetch(init?: RequestInit) {
    const method = init?.method ?? 'GET'
    if (method === 'POST') {
        const body = JSON.parse(String(init?.body))
        calls.push({ method, body })
        const created = {
            type: 'commands',
            id: '99',
            attributes: {
                project_id: 7,
                description: '',
                category: '',
                shortcut: '',
                kind: 'run',
                run: null,
                ...body,
            },
        }
        return Promise.resolve({ ok: true, json: () => Promise.resolve({ data: created }) })
    }
    const data = projectCommands.map(({ id, ...attributes }) => ({ type: 'commands', id: String(id), attributes }))
    return Promise.resolve({ ok: true, json: () => Promise.resolve({ data }) })
}

function fakeFetch(url: string, init?: RequestInit) {
    if (url === '/api/projects/7/commands') return commandsFetch(init)
    if (url.startsWith('/api/commands/')) {
        return Promise.resolve({ ok: true, status: 204, json: () => Promise.resolve({}) })
    }
    if (url === '/api/settings/remote-control') return remoteControlFetch(init)
    if (url === '/api/settings/appearance') return appearanceFetch(init)
    if (url === '/api/global-settings') {
        calls.push({ method: init?.method ?? 'GET', body: JSON.parse(String(init?.body)) })
        const { status, body } = globalPatch
        return Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(body) })
    }
    if (url === '/api/settings/editor') {
        const method = init?.method ?? 'GET'
        const body = init?.body ? JSON.parse(String(init.body)) : undefined
        calls.push({ method, body })
        if (method === 'PATCH') savedEditor = { ...body, customized: true }
        return Promise.resolve({ ok: true, json: () => Promise.resolve({ data: { attributes: savedEditor } }) })
    }
    if (url.startsWith('/api/projects')) {
        return Promise.resolve({ ok: true, json: () => Promise.resolve(pageState.props.projects) })
    }
    return Promise.resolve({ ok: true, json: () => Promise.resolve([]) })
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
    return {
        w: wrapper,
        pinia,
        layout,
        editorSettings: useEditorSettingsStore(pinia),
        appearanceSettings: useAppearanceSettingsStore(pinia),
    }
}

beforeEach(() => {
    calls = []
    savedEditor = {
        font_family: 'dank-mono',
        font_size: 13,
        hide_hidden: false,
        hide_ignored: false,
        hidden_patterns: [],
        customized: false,
    }
    globalPatch = { status: 200, body: { max_agents_per_project: 25 } }
    remoteControl = { status: 200, enabled: false }
    appearance = { ui_font_size: 13 }
    projectCommands = [
        { id: 1, project_id: 7, label: 'dev', command: 'npm run dev', description: '', category: '', shortcut: '', kind: 'run', run: null },
    ]
    localStorage.clear()
    document.documentElement.style.removeProperty('--ui-scale')
    httpGetMock.mockReset()
    httpPostMock.mockReset()
    httpPatchMock.mockReset()
    vi.mocked(router.visit).mockClear()
    vi.mocked(router.reload).mockClear()
    pageState.component = 'Home'
    pageState.url = '/'
    httpPatchMock.mockImplementation((url: string, payload: Record<string, unknown>) => {
        const { get: _g, post: _p, patch: _pa, ...body } = payload
        if (url === '/api/settings/remote-control') {
            calls.push({ method: 'PATCH', body })
            if (remoteControl.status >= 400) {
                return Promise.reject({ error: remoteControl.error ?? 'Save failed' })
            }
            remoteControl.enabled = Boolean(body.enabled)
            return Promise.resolve({
                data: { attributes: { enabled: remoteControl.enabled, path: '/custom/claude/.claude.json' } },
            })
        }
        if (url === '/api/global-settings') {
            calls.push({ method: 'PATCH', body })
            if (globalPatch.status >= 400) {
                return Promise.reject(globalPatch.body)
            }
            return Promise.resolve(globalPatch.body)
        }
        return Promise.resolve({})
    })
    httpGetMock.mockImplementation((url: string) => {
        if (url === '/api/settings/remote-control') {
            if (remoteControl.status >= 400) {
                return Promise.reject({ error: remoteControl.error ?? 'Load failed' })
            }
            return Promise.resolve({
                data: { attributes: { enabled: remoteControl.enabled, path: '/custom/claude/.claude.json' } },
            })
        }
        if (url === '/api/global-settings') {
            return Promise.resolve(pageState.props.global_settings)
        }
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
                        {
                            project_id: 7,
                            slug: 'acme-web',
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
    vi.stubGlobal('fetch', vi.fn(fakeFetch))
    Object.defineProperty(document, 'fonts', { value: { load: () => Promise.resolve([]) }, configurable: true })
})

afterEach(() => {
    wrapper?.unmount()
    wrapper = undefined
    vi.unstubAllGlobals()
})

describe('SettingsModal', () => {
    it('renders the dialog with global groups and defaults to AI Models', async () => {
        const { w } = await openModal()

        expect(w.find('[role="dialog"]').exists()).toBe(true)
        expect(w.find('[data-testid="settings-nav-group-ai"]').text()).toContain('AI')
        expect(w.find('[data-testid="settings-nav-group-app"]').text()).toContain('App')
        expect(w.find('[data-section="models"]').attributes('aria-current')).toBe('page')
        expect(w.find('[data-testid="stub-providers"]').exists()).toBe(true)
    })

    it('switches between global sections and legacy agent sub-tabs', async () => {
        const { w } = await openModal()

        await w.get('[data-section="agents"]').trigger('click')
        await flushPromises()
        expect(w.find('[data-testid="agents-tab"]').exists()).toBe(true)

        await w.get('[data-agents-subtab="templates"]').trigger('click')
        expect(w.find('[data-testid="stub-templates"]').exists()).toBe(true)

        await w.get('[data-agents-subtab="permissions"]').trigger('click')
        expect(w.find('[data-testid="stub-permissions"]').exists()).toBe(true)

        await w.get('[data-section="plugins"]').trigger('click')
        expect(w.find('[data-testid="stub-plugins"]').exists()).toBe(true)

        await w.get('[data-section="editor"]').trigger('click')
        expect(w.find('[data-testid="editor-section"]').exists()).toBe(true)
        expect(w.get('[data-section="editor"]').attributes('aria-current')).toBe('page')
    })

    it('opens directly to a project section and shows per-section custom counts', async () => {
        const { w } = await openModal('commands', 'salut-ai')

        expect(w.find('[data-testid="settings-nav-group-project"]').text()).toContain('Project')
        expect(w.find('[data-section="commands"]').attributes('aria-current')).toBe('page')
        expect(w.find('[data-testid="settings-nav-custom-agents"]').text()).toBe('2 custom')
    })

    it('switches scope via the ScopeSwitcher without navigating away', async () => {
        const { w, layout } = await openModal()

        await w.find('[data-testid="settings-scope-trigger"]').trigger('click')
        expect(w.find('[data-testid="scope-custom-count-salut-ai"]').text()).toBe('3 custom')
        expect(w.find('[data-testid="scope-custom-count-keera-agent"]').exists()).toBe(false)

        await w.find('[data-testid="scope-option-salut-ai"]').trigger('click')
        await flushPromises()

        expect(layout.settingsProjectSlug).toBe('salut-ai')
        expect(layout.settingsSection).toBe('general')
        expect(router.visit).not.toHaveBeenCalled()
    })

    it('closes on Escape and backdrop click when there are no unsaved changes', async () => {
        const { layout } = await openModal()
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', cancelable: true }))
        expect(layout.settingsSection).toBeNull()

        wrapper?.unmount()
        const second = await openModal()
        await second.w.find('[data-testid="settings-backdrop"]').trigger('click')
        expect(second.layout.settingsSection).toBeNull()
        expect(router.visit).not.toHaveBeenCalled()
    })

    it('leaves the /settings deep link for the dashboard when closed', async () => {
        pageState.component = 'settings/Index'
        const { w } = await openModal()

        await w.get('[aria-label="Close settings"]').trigger('click')
        expect(router.visit).toHaveBeenCalledWith('/', { replace: true })
    })

    it('guards closing with an unsaved-changes prompt in the footer bar', async () => {
        const { w, pinia, layout } = await openModal()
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
        const { w, pinia, layout } = await openModal()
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
        const { w, layout } = await openModal('add-project')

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

        const { w, layout } = await openModal('add-project')
        await w.find('[data-testid="add-project-folder"]').setValue('~/code/billing-api')
        await w.find('[data-testid="add-project-name"]').setValue('Billing API')
        await w.find('form').trigger('submit')
        await flushPromises()

        expect(layout.settingsProjectSlug).toBe('billing-api')
        expect(layout.settingsSection).toBe('general')
    })

    describe('Editor', () => {
        it('previews edits live, then saves them through the footer', async () => {
            const { w, editorSettings } = await openModal('editor')
            const save = w.get('[data-testid="settings-footer-save"]')

            expect(save.attributes('disabled')).toBeDefined()

            await w.get('[data-testid="font-family"]').setValue('jetbrains-mono')
            await w.get('[data-preset="16"]').trigger('click')

            const preview = w.get('[data-testid="font-preview"]').attributes('style')
            expect(preview).toContain('JetBrains Mono')
            expect(preview).toContain('16px')
            expect(w.get('[data-testid="settings-footer-status"]').text()).toBe('Unsaved changes')
            expect(editorSettings.font.fontSize).toBe(13)

            await save.trigger('click')
            await flushPromises()

            expect(calls.at(-1)).toEqual({
                method: 'PATCH',
                body: expect.objectContaining({ font_family: 'jetbrains-mono', font_size: 16 }),
            })
            expect(editorSettings.font).toEqual({ fontFamily: expect.stringContaining('JetBrains Mono'), fontSize: 16 })
            expect(w.get('[data-testid="settings-footer-status"]').text()).toBe('✓ All changes saved')
        })

        it('saves the Files filters and hide patterns', async () => {
            const { w, editorSettings } = await openModal('editor')
            const files = w.get('[data-testid="file-filters"]')

            await files.get('[data-filter="hide_ignored"]').trigger('click')
            const pattern = files.get('input')
            await pattern.setValue(' *.log ')
            await pattern.trigger('keydown', { key: 'Enter' })
            await pattern.setValue('build/')
            await pattern.trigger('keydown', { key: ',' })
            expect(files.get('[data-filter="hide_ignored"]').attributes('aria-pressed')).toBe('true')

            await w.get('[data-testid="settings-footer-save"]').trigger('click')
            await flushPromises()

            expect(calls.at(-1)?.body).toMatchObject({
                hide_hidden: false,
                hide_ignored: true,
                hidden_patterns: ['*.log', 'build/'],
            })
            expect(editorSettings.fileFilters).toEqual({
                hide_hidden: false,
                hide_ignored: true,
                hidden_patterns: ['*.log', 'build/'],
            })
        })

        it('clamps the size stepper to 11-20', async () => {
            const { w } = await openModal('editor')
            const input = w.get('[data-testid="font-size-input"]')

            await input.setValue('40')
            expect(w.get('[data-testid="font-size-badge"]').text()).toBe('20px')
            expect(w.get('[aria-label="Increase font size"]').attributes('disabled')).toBeDefined()

            await input.setValue('2')
            expect(w.get('[data-testid="font-size-badge"]').text()).toBe('11px')
        })

        it('Discard restores the saved editor values', async () => {
            const { w } = await openModal('editor')

            await w.get('[data-preset="20"]').trigger('click')
            await w.get('[data-testid="settings-footer-discard"]').trigger('click')

            expect(w.get('[data-testid="font-size-badge"]').text()).toBe('13px')
            expect(calls.some(c => c.method === 'PATCH')).toBe(false)
        })
    })

    describe('Agents & Remote Control', () => {
        it('saves the max agents limit through the footer', async () => {
            const { w, layout } = await openModal('agents')
            const input = w.get('[data-testid="max-agents"]')
            const save = w.get('[data-testid="settings-footer-save"]')

            expect((input.element as HTMLInputElement).value).toBe('10')
            expect(save.attributes('disabled')).toBeDefined()

            await input.setValue('250')
            await input.trigger('change')
            expect((input.element as HTMLInputElement).value).toBe('100')

            await input.setValue('25')
            await input.trigger('change')
            expect(w.get('[data-testid="settings-footer-status"]').text()).toBe('Unsaved changes')
            await save.trigger('click')
            await flushPromises()

            expect(calls.filter(c => c.method === 'PATCH')).toEqual([{ method: 'PATCH', body: { max_agents_per_project: 25 } }])
            expect(layout.maxAgentsPerProject).toBe(25)
            expect(router.reload).toHaveBeenCalledWith({ only: ['global_settings'] })
            expect(w.get('[data-testid="settings-footer-status"]').text()).toBe('✓ All changes saved')
        })

        it('saves editor and agent edits together, and Discard drops both', async () => {
            const { w, layout } = await openModal('agents')
            await w.get('[data-testid="max-agents"]').setValue('7')
            await w.get('[data-testid="max-agents"]').trigger('change')
            await w.get('[data-section="editor"]').trigger('click')
            await w.get('[data-preset="16"]').trigger('click')

            await w.get('[data-testid="settings-footer-discard"]').trigger('click')
            expect(w.get('[data-testid="settings-footer-save"]').attributes('disabled')).toBeDefined()

            await w.get('[data-preset="16"]').trigger('click')
            await w.get('[data-section="agents"]').trigger('click')
            expect((w.get('[data-testid="max-agents"]').element as HTMLInputElement).value).toBe('10')
            await w.get('[data-testid="max-agents"]').setValue('7')
            await w.get('[data-testid="max-agents"]').trigger('change')
            await w.get('[data-testid="settings-footer-save"]').trigger('click')
            await flushPromises()

            expect(calls.filter(c => c.method === 'PATCH')).toHaveLength(2)
            expect(calls).toContainEqual({ method: 'PATCH', body: { max_agents_per_project: 7 } })
            expect(layout.maxAgentsPerProject).toBe(25)
        })

        it('shows the server error when the max agents limit is rejected', async () => {
            globalPatch = { status: 422, body: { error: 'max_agents_per_project must be an integer between 1 and 100' } }
            const { w, layout } = await openModal('agents')

            await w.get('[data-testid="max-agents"]').setValue('5')
            await w.get('[data-testid="max-agents"]').trigger('change')
            await w.get('[data-testid="settings-footer-save"]').trigger('click')
            await flushPromises()

            expect(w.get('[data-testid="settings-footer-status"]').text()).toContain('between 1 and 100')
            expect(layout.maxAgentsPerProject).toBe(10)
            expect(router.reload).not.toHaveBeenCalled()
        })

        it('loads the Remote Control toggle from ~/.claude.json', async () => {
            remoteControl.enabled = true
            const { w } = await openModal('agents')
            const toggle = w.get('[data-testid="remote-control"]')

            expect(toggle.attributes('aria-pressed')).toBe('true')
            expect(w.text()).toContain('Applies to new Claude sessions; running agents are unaffected')
            expect(w.get('[data-testid="remote-control-hint"]').text()).toContain('/custom/claude/.claude.json')
        })

        it('saves the Remote Control toggle on and off through the footer', async () => {
            const { w } = await openModal('agents')
            const toggle = () => w.get('[data-testid="remote-control"]')
            const save = w.get('[data-testid="settings-footer-save"]')

            expect(toggle().attributes('aria-pressed')).toBe('false')
            await toggle().trigger('click')
            expect(toggle().attributes('aria-pressed')).toBe('true')
            expect(w.get('[data-testid="settings-footer-status"]').text()).toBe('Unsaved changes')

            await save.trigger('click')
            await flushPromises()
            expect(calls.filter(c => c.method === 'PATCH')).toEqual([{ method: 'PATCH', body: { enabled: true } }])
            expect(toggle().attributes('aria-pressed')).toBe('true')
            expect(w.get('[data-testid="settings-footer-status"]').text()).toBe('✓ All changes saved')

            await toggle().trigger('click')
            await save.trigger('click')
            await flushPromises()
            expect(calls.filter(c => c.method === 'PATCH').at(-1)).toEqual({ method: 'PATCH', body: { enabled: false } })
            expect(toggle().attributes('aria-pressed')).toBe('false')
        })

        it('Discard reverts the Remote Control toggle without saving', async () => {
            const { w } = await openModal('agents')
            const toggle = () => w.get('[data-testid="remote-control"]')

            await toggle().trigger('click')
            await w.get('[data-testid="settings-footer-discard"]').trigger('click')

            expect(toggle().attributes('aria-pressed')).toBe('false')
            expect(calls.some(c => c.method === 'PATCH')).toBe(false)
        })

        it('disables the toggle and shows the error when ~/.claude.json is invalid', async () => {
            remoteControl = { status: 409, enabled: false, error: '/home/me/.claude.json is not valid JSON' }
            const { w } = await openModal('agents')
            const toggle = w.get('[data-testid="remote-control"]')

            expect(toggle.attributes('disabled')).toBeDefined()
            await toggle.trigger('click')
            expect(w.get('[data-testid="settings-footer-save"]').attributes('disabled')).toBeDefined()
            expect(w.get('[data-testid="remote-control-error"]').text()).toContain('not valid JSON')
        })
    })

    describe('Appearance', () => {
        const uiScale = () => Number(document.documentElement.style.getPropertyValue('--ui-scale'))

        async function openAppearance() {
            const opened = await openModal('editor')
            await opened.appearanceSettings.load()
            await flushPromises()
            return opened
        }

        it('previews the UI font size across the app, then saves it', async () => {
            const { w } = await openAppearance()
            expect(uiScale()).toBe(1)

            await w.get('[data-testid="ui-font-size-slider"]').setValue('18')
            expect(w.get('[data-testid="ui-font-size-badge"]').text()).toBe('18px')
            expect(uiScale()).toBeCloseTo(18 / 13)
            expect(w.get('[data-testid="settings-footer-status"]').text()).toBe('Unsaved changes')

            await w.get('[data-testid="settings-footer-save"]').trigger('click')
            await flushPromises()
            expect(calls.filter(c => c.method === 'PATCH')).toEqual([{ method: 'PATCH', body: { ui_font_size: 18 } }])
            expect(localStorage.getItem('keera.ui-font-size')).toBe('18')
            expect(w.get('[data-testid="settings-footer-status"]').text()).toBe('✓ All changes saved')
        })

        it('clamps the stepper to 11-18 and resets to the default', async () => {
            appearance = { ui_font_size: 11 }
            const { w } = await openAppearance()

            expect(w.get('[aria-label="Decrease UI font size"]').attributes('disabled')).toBeDefined()
            await w.get('[data-testid="ui-font-size-input"]').setValue('40')
            expect(w.get('[data-testid="ui-font-size-badge"]').text()).toBe('18px')
            expect(w.get('[aria-label="Increase UI font size"]').attributes('disabled')).toBeDefined()

            await w.get('[data-testid="ui-font-size-reset"]').trigger('click')
            expect(w.get('[data-testid="ui-font-size-badge"]').text()).toBe('13px')
            expect(uiScale()).toBe(1)
            expect(w.get('[data-testid="ui-font-size-reset"]').attributes('disabled')).toBeDefined()
        })

        it('puts the saved size back when discarded or when Discard & close is chosen', async () => {
            appearance = { ui_font_size: 15 }
            const { w, layout } = await openAppearance()

            await w.get('[data-ui-preset="11"]').trigger('click')
            expect(uiScale()).toBeCloseTo(11 / 13)
            await w.get('[data-testid="settings-footer-discard"]').trigger('click')
            expect(uiScale()).toBeCloseTo(15 / 13)

            await w.get('[data-ui-preset="18"]').trigger('click')
            await w.get('[data-testid="settings-backdrop"]').trigger('click')
            await flushPromises()
            await w.get('[data-testid="settings-discard-close"]').trigger('click')
            expect(layout.settingsSection).toBeNull()
            expect(uiScale()).toBeCloseTo(15 / 13)
            expect(calls.some(c => c.method === 'PATCH')).toBe(false)
        })
    })

    describe('Project Commands', () => {
        it('lists the selected project commands, creates new ones, and deletes them', async () => {
            const { w } = await openModal('commands', 'acme-web')
            const pane = w.get('[data-pane="commands"]')

            expect(pane.text()).toContain('/dev')

            await pane.findAll('button').find(b => b.text() === 'New command')!.trigger('click')
            const [label, cmd] = pane.findAll('form input, form textarea')
            await label.setValue('build')
            await cmd.setValue('npm run build')
            await pane.get('form').trigger('submit')
            await flushPromises()

            expect(calls).toContainEqual({ method: 'POST', body: { label: 'build', command: 'npm run build' } })
            expect(pane.text()).toContain('/build')

            await pane.get('button[title="Delete"]').trigger('click')
            await flushPromises()

            expect(fetch).toHaveBeenCalledWith('/api/commands/1', expect.objectContaining({ method: 'DELETE' }))
            expect(pane.text()).not.toContain('/dev')
        })

        it('shows an error when the project commands cannot be loaded', async () => {
            vi.mocked(fetch).mockImplementation((url, init) =>
                url === '/api/projects/7/commands'
                    ? Promise.resolve({ ok: false, status: 500, json: () => Promise.resolve({}) } as Response)
                    : fakeFetch(String(url), init) as Promise<Response>,
            )

            const { w } = await openModal('commands', 'acme-web')

            expect(w.find('[data-testid="commands-error"]').exists()).toBe(true)
        })
    })
})
