// @vitest-environment happy-dom
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { reactive, ref } from 'vue'
import { useAppLayoutStore } from '@/stores/appLayoutStore'
import { useSettingsFormStore } from '@/stores/settingsFormStore'
import Settings from './Index.vue'

const visitMock = vi.fn()
const httpGetMock = vi.fn()
const httpPostMock = vi.fn()

const pageState = reactive({
    component: 'settings/Index',
    url: '/settings',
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
    Head: { render: () => null },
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

const mountedWrappers: ReturnType<typeof mount>[] = []

function mountAt(url: string) {
    pageState.url = url
    window.history.replaceState({}, '', url)
    const pinia = createPinia()
    const wrapper = mount(Settings, {
        global: {
            plugins: [pinia, PiniaColada],
            stubs: {
                ProvidersTab: { template: '<div data-testid="stub-providers" />' },
                LegacyAgentsSection: { template: '<div data-testid="stub-agents" />' },
                LegacyEditorSection: { template: '<div data-testid="stub-editor" />' },
                PluginsTab: { template: '<div data-testid="stub-plugins" />' },
                ProjectCommandsSection: { template: '<div data-testid="stub-commands" />' },
            },
        },
    })
    mountedWrappers.push(wrapper)
    return { wrapper, pinia }
}

beforeEach(() => {
    visitMock.mockReset()
    httpGetMock.mockReset()
    httpPostMock.mockReset()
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
    while (mountedWrappers.length) mountedWrappers.pop()?.unmount()
    vi.unstubAllGlobals()
})

describe('Settings full-page shell', () => {
    it('renders global groups and defaults to AI Models', async () => {
        const { wrapper } = mountAt('/settings')
        await flushPromises()

        expect(wrapper.find('[data-testid="settings-nav-group-ai"]').text()).toContain('AI')
        expect(wrapper.find('[data-testid="settings-nav-group-app"]').text()).toContain('App')
        expect(wrapper.find('[data-section="models"]').attributes('aria-current')).toBe('page')
        expect(wrapper.find('[data-testid="stub-providers"]').exists()).toBe(true)
    })

    it('deep-links to global and project sections via query params', async () => {
        const { wrapper: editorWrapper } = mountAt('/settings?section=editor')
        await flushPromises()
        expect(editorWrapper.find('[data-section="editor"]').attributes('aria-current')).toBe('page')
        expect(editorWrapper.find('[data-testid="stub-editor"]').exists()).toBe(true)

        const { wrapper: projectWrapper } = mountAt('/settings?project=salut-ai&section=commands')
        await flushPromises()
        expect(projectWrapper.find('[data-testid="settings-nav-group-project"]').text()).toContain('Project')
        expect(projectWrapper.find('[data-section="commands"]').attributes('aria-current')).toBe('page')
        expect(projectWrapper.find('[data-testid="stub-commands"]').exists()).toBe(true)
        expect(projectWrapper.find('[data-testid="settings-nav-custom-agents"]').text()).toBe('2 custom')
    })

    it('shows per-project override counts in the scope switcher and switches scope', async () => {
        const { wrapper } = mountAt('/settings')
        await flushPromises()

        await wrapper.find('[data-testid="settings-scope-trigger"]').trigger('click')
        expect(wrapper.find('[data-testid="scope-custom-count-salut-ai"]').text()).toBe('3 custom')
        expect(wrapper.find('[data-testid="scope-custom-count-keera-agent"]').exists()).toBe(false)

        await wrapper.find('[data-testid="scope-option-salut-ai"]').trigger('click')
        expect(visitMock).toHaveBeenCalledWith('/settings?project=salut-ai&section=general', {
            preserveState: true,
            preserveScroll: true,
        })
    })

    it('opens inline Add Project view and submits to POST /api/projects', async () => {
        httpPostMock.mockResolvedValueOnce({
            id: 3,
            name: 'Billing API',
            slug: 'billing-api',
            path: '~/code/billing-api',
            language: 'Other',
            workspace_id: null,
        })

        const { wrapper } = mountAt('/settings?section=add-project')
        await flushPromises()

        expect(wrapper.find('[data-testid="settings-add-project"]').exists()).toBe(true)
        await wrapper.find('[data-testid="add-project-folder"]').setValue('~/code/billing-api')
        await wrapper.find('[data-testid="add-project-name"]').setValue('Billing API')
        await wrapper.find('form').trigger('submit')
        await flushPromises()

        expect(httpPostMock).toHaveBeenCalled()
        expect(visitMock).toHaveBeenCalledWith('/settings?project=billing-api&section=general', {
            preserveState: true,
            preserveScroll: true,
        })
    })

    it('wires the bottom Save and Discard bar through the shared form registry store', async () => {
        const { wrapper, pinia } = mountAt('/settings')
        await flushPromises()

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

        expect(wrapper.find('[data-testid="settings-footer-status"]').text()).toBe('Unsaved changes')
        await wrapper.find('[data-testid="settings-footer-save"]').trigger('click')
        await flushPromises()
        expect(save).toHaveBeenCalledTimes(1)
        expect(wrapper.find('[data-testid="settings-footer-status"]').text()).toBe('✓ All changes saved')
    })

    it('returns to the last non-settings route on Escape', async () => {
        const { pinia } = mountAt('/settings')
        const layout = useAppLayoutStore(pinia)
        layout.lastNonSettingsUrl = '/keera-agent/tasks'
        await flushPromises()

        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', cancelable: true }))
        expect(visitMock).toHaveBeenCalledWith('/keera-agent/tasks')
    })

    it('ignores Escape when triggered inside an input, textarea, select, or open dialog', async () => {
        const { wrapper } = mountAt('/settings?section=add-project')
        await flushPromises()

        const folderInput = wrapper.find('[data-testid="add-project-folder"]').element
        folderInput.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }))
        expect(visitMock).not.toHaveBeenCalled()

        const textarea = document.createElement('textarea')
        document.body.appendChild(textarea)
        textarea.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }))
        expect(visitMock).not.toHaveBeenCalled()
        textarea.remove()

        const dialog = document.createElement('div')
        dialog.setAttribute('role', 'dialog')
        document.body.appendChild(dialog)
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', cancelable: true }))
        expect(visitMock).not.toHaveBeenCalled()
        dialog.remove()
    })
})
