// @vitest-environment happy-dom
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useSettingsFormStore } from '@/stores/settingsFormStore'
import ProjectPluginsSection from './ProjectPluginsSection.vue'

const httpGetMock = vi.fn()
const httpPatchMock = vi.fn()
const httpDeleteMock = vi.fn()

vi.mock('@inertiajs/vue3', () => ({
    useHttp: (initial: Record<string, unknown> = {}) => {
        const instance: Record<string, unknown> = {
            ...initial,
            get: (url: string, opts?: unknown) => httpGetMock(url, opts),
            patch: (url: string, opts?: unknown) => httpPatchMock(url, { ...instance }, opts),
            delete: (url: string, opts?: unknown) => httpDeleteMock(url, opts),
        }
        return instance
    },
}))

const project = {
    id: 7,
    name: 'acme-web',
    slug: 'acme-web',
    path: '~/code/acme-web',
    language: 'TypeScript',
    workspace_id: null,
    claude_status: 'idle' as const,
    system_prompt: null,
}

const jiraPlugin = (overrides = {}) => ({
    slug: 'jira',
    name: 'Jira',
    description: 'Search, update and log work on Jira issues.',
    version: '0.1.0',
    path: '/app/plugins/jira',
    source: 'builtin',
    config_schema: [
        {
            key: 'project_key',
            label: 'Jira project',
            description: 'Tasks link to issues in this project.',
            type: 'string',
            placeholder: 'e.g. SAL',
            default: '',
        },
        {
            key: 'sync_tasks',
            label: 'Create tasks from my issues',
            description: 'Issues assigned to you show up in Tasks.',
            type: 'boolean',
            default: false,
        },
    ],
    global_active: true,
    enabled: null,
    effective_enabled: true,
    config: {},
    ...overrides,
})

function mountSection() {
    const pinia = createPinia()
    const wrapper = mount(ProjectPluginsSection, {
        props: { project },
        global: { plugins: [pinia, PiniaColada] },
    })
    return { wrapper, formStore: useSettingsFormStore(pinia) }
}

beforeEach(() => {
    httpGetMock.mockReset()
    httpPatchMock.mockReset()
    httpDeleteMock.mockReset()
})

describe('ProjectPluginsSection', () => {
    it('renders inherited global plugin state and inline config schema', async () => {
        httpGetMock.mockResolvedValue({ data: [jiraPlugin()] })
        const { wrapper } = mountSection()
        await flushPromises()

        expect(wrapper.get('[data-testid="plugin-badge-jira"]').text()).toBe('Global')
        expect(wrapper.find('[data-testid="reset-plugin-jira"]').exists()).toBe(false)
        expect(wrapper.find('[data-testid="plugin-config-jira"]').exists()).toBe(true)
    })

    it('toggles per-project override and resets back to global inheritance', async () => {
        let current = jiraPlugin()
        httpGetMock.mockImplementation(() => Promise.resolve({ data: [current] }))
        httpPatchMock.mockImplementation((_url: string, body: Record<string, unknown>) => {
            current = jiraPlugin({
                enabled: body.enabled as boolean,
                effective_enabled: body.enabled as boolean,
            })
            return Promise.resolve({ data: current })
        })
        httpDeleteMock.mockImplementation(() => {
            current = jiraPlugin({ enabled: null, effective_enabled: true, config: {} })
            return Promise.resolve(undefined)
        })

        const { wrapper } = mountSection()
        await flushPromises()

        await wrapper.get('button[aria-label="Use Jira in this project"]').trigger('click')
        await flushPromises()

        expect(httpPatchMock).toHaveBeenCalledWith(
            '/api/projects/7/plugins/jira',
            expect.objectContaining({ enabled: false }),
            expect.any(Object),
        )
        expect(wrapper.get('[data-testid="plugin-badge-jira"]').text()).toBe('Custom')
        expect(wrapper.find('[data-testid="plugin-config-jira"]').exists()).toBe(false)

        await wrapper.get('[data-testid="reset-plugin-jira"]').trigger('click')
        await flushPromises()

        expect(httpDeleteMock).toHaveBeenCalledWith('/api/projects/7/plugins/jira', expect.any(Object))
        expect(wrapper.get('[data-testid="plugin-badge-jira"]').text()).toBe('Global')
    })

    it('stages inline config edits in settingsFormStore and saves or discards via the shared footer', async () => {
        let current = jiraPlugin()
        httpGetMock.mockImplementation(() => Promise.resolve({ data: [current] }))
        httpPatchMock.mockImplementation((_url: string, body: Record<string, unknown>) => {
            current = jiraPlugin({ config: (body.config as Record<string, unknown>) ?? {} })
            return Promise.resolve({ data: current })
        })

        const { wrapper, formStore } = mountSection()
        await flushPromises()

        expect(formStore.dirty).toBe(false)

        await wrapper.get('[data-testid="plugin-config-input-jira-project_key"]').setValue('SAL')
        await wrapper.get('[data-testid="plugin-config-switch-jira-sync_tasks"]').trigger('click')
        expect(formStore.dirty).toBe(true)

        formStore.discardAll()
        await flushPromises()
        expect(formStore.dirty).toBe(false)
        expect(
            (wrapper.get('[data-testid="plugin-config-input-jira-project_key"]').element as HTMLInputElement)
                .value,
        ).toBe('')

        await wrapper.get('[data-testid="plugin-config-input-jira-project_key"]').setValue('KEERA')
        await wrapper.get('[data-testid="plugin-config-switch-jira-sync_tasks"]').trigger('click')
        await formStore.saveAll()
        await flushPromises()

        expect(httpPatchMock).toHaveBeenCalledWith(
            '/api/projects/7/plugins/jira',
            expect.objectContaining({
                config: { project_key: 'KEERA', sync_tasks: true },
            }),
            expect.any(Object),
        )
        expect(formStore.dirty).toBe(false)
    })

    it('resets drafts and loads the target project config when switching projects', async () => {
        const projectB = {
            ...project,
            id: 8,
            name: 'beta-api',
            slug: 'beta-api',
            path: '~/code/beta-api',
        }

        httpGetMock.mockImplementation((url: string) => {
            if (url === '/api/projects/7/plugins') {
                return Promise.resolve({ data: [jiraPlugin({ config: {} })] })
            }
            if (url === '/api/projects/8/plugins') {
                return Promise.resolve({
                    data: [jiraPlugin({ config: { project_key: 'SAL', sync_tasks: true } })],
                })
            }
            return Promise.resolve({ data: [] })
        })

        const { wrapper, formStore } = mountSection()
        await flushPromises()

        expect(
            (wrapper.get('[data-testid="plugin-config-input-jira-project_key"]').element as HTMLInputElement)
                .value,
        ).toBe('')
        expect(formStore.dirty).toBe(false)

        await wrapper.setProps({ project: projectB })
        await flushPromises()

        expect(formStore.dirty).toBe(false)
        expect(
            (wrapper.get('[data-testid="plugin-config-input-jira-project_key"]').element as HTMLInputElement)
                .value,
        ).toBe('SAL')
        expect(
            wrapper.get('[data-testid="plugin-config-switch-jira-sync_tasks"]').attributes('aria-checked'),
        ).toBe('true')

        await wrapper.get('[data-testid="plugin-config-input-jira-project_key"]').setValue('UNSAVED')
        expect(formStore.dirty).toBe(true)

        await wrapper.setProps({ project })
        await flushPromises()

        expect(formStore.dirty).toBe(false)
        expect(
            (wrapper.get('[data-testid="plugin-config-input-jira-project_key"]').element as HTMLInputElement)
                .value,
        ).toBe('')
        expect(
            wrapper.get('[data-testid="plugin-config-switch-jira-sync_tasks"]').attributes('aria-checked'),
        ).toBe('false')
    })
})
