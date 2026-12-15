// @vitest-environment happy-dom
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import GlobalMcpServersSection from './GlobalMcpServersSection.vue'
import McpServerFormModal from './McpServerFormModal.vue'
import ProjectMcpServersSection from './ProjectMcpServersSection.vue'
import { findSection } from './registry'

const mockHttpGet = vi.fn()
const mockHttpPost = vi.fn()
const mockHttpPatch = vi.fn()
const mockHttpDelete = vi.fn()

vi.mock('@inertiajs/vue3', () => ({
    useHttp: (initial?: Record<string, unknown>) => ({
        ...initial,
        get: (url: string) => mockHttpGet(url),
        post: (url: string) => mockHttpPost(url, initial),
        patch: (url: string) => mockHttpPatch(url, initial),
        delete: (url: string) => mockHttpDelete(url),
    }),
}))

const sampleProject = {
    id: 7,
    name: 'Salut AI',
    slug: 'salut-ai',
    path: '/tmp/salut-ai',
    language: 'python',
    workspace_id: null,
}

beforeEach(() => {
    vi.clearAllMocks()
})

describe('GlobalMcpServersSection', () => {
    it('renders global MCP servers and toggles enabled and provider pills', async () => {
        mockHttpGet.mockResolvedValue({
            data: [
                {
                    id: 1,
                    type: 'mcp_server',
                    attributes: {
                        project_id: null,
                        name: 'github',
                        transport: 'stdio',
                        command: 'npx',
                        args: ['@modelcontextprotocol/server-github'],
                        url: null,
                        env: {},
                        enabled: true,
                        providers: ['claude', 'codex'],
                        source: 'user',
                    },
                },
            ],
        })
        mockHttpPatch.mockResolvedValue({
            data: {
                id: 1,
                type: 'mcp_server',
                attributes: {
                    project_id: null,
                    name: 'github',
                    transport: 'stdio',
                    command: 'npx',
                    args: ['@modelcontextprotocol/server-github'],
                    url: null,
                    env: {},
                    enabled: false,
                    providers: ['claude', 'codex'],
                    source: 'user',
                },
            },
        })

        const pinia = createPinia()
        const wrapper = mount(GlobalMcpServersSection, {
            props: {
                scope: 'global',
                project: null,
                section: findSection('global', 'mcp'),
            },
            global: { plugins: [pinia, PiniaColada] },
        })
        await flushPromises()

        expect(wrapper.text()).toContain('github')
        expect(wrapper.text()).toContain('npx @modelcontextprotocol/server-github')
        expect(wrapper.text()).toContain('Running')

        await wrapper.get('[data-testid="mcp-provider-github-gemini"]').trigger('click')
        await flushPromises()
        expect(mockHttpPatch).toHaveBeenCalledWith('/api/mcp-servers/1', {
            providers: ['claude', 'codex', 'gemini'],
        })

        await wrapper.get('[data-testid="mcp-toggle-github"]').trigger('click')
        await flushPromises()
        expect(mockHttpPatch).toHaveBeenCalledWith('/api/mcp-servers/1', {
            enabled: false,
        })
    })
})

describe('ProjectMcpServersSection', () => {
    it('renders global and project-only servers, toggles connection, and resets override', async () => {
        mockHttpGet.mockResolvedValue({
            data: [
                {
                    id: 1,
                    type: 'mcp_server',
                    attributes: {
                        project_id: null,
                        name: 'github',
                        transport: 'stdio',
                        command: 'npx',
                        args: ['@modelcontextprotocol/server-github'],
                        url: null,
                        env: {},
                        enabled: true,
                        providers: ['claude', 'codex', 'gemini'],
                        source: 'user',
                        scope: 'global',
                        effective_enabled: false,
                        has_override: true,
                        override_enabled: false,
                    },
                },
                {
                    id: 2,
                    type: 'mcp_server',
                    attributes: {
                        project_id: 7,
                        name: 'postgres',
                        transport: 'stdio',
                        command: 'uvx',
                        args: ['mcp-server-postgres'],
                        url: null,
                        env: {},
                        enabled: true,
                        providers: ['claude'],
                        source: 'user',
                        scope: 'project',
                        effective_enabled: true,
                        has_override: false,
                        override_enabled: null,
                    },
                },
            ],
        })
        mockHttpPatch.mockResolvedValue({ data: null })
        mockHttpDelete.mockResolvedValue(undefined)

        const pinia = createPinia()
        const wrapper = mount(ProjectMcpServersSection, {
            props: {
                scope: 'project',
                project: sampleProject as never,
                section: findSection('project', 'mcp'),
            },
            global: { plugins: [pinia, PiniaColada] },
        })
        await flushPromises()

        const githubRow = wrapper.get('[data-testid="project-mcp-row-github"]')
        expect(githubRow.text()).toContain('From All projects')
        expect(githubRow.text()).toContain('Disconnected')
        expect(githubRow.text()).toContain('Connect')
        expect(githubRow.text()).toContain('Reset to global')

        const postgresRow = wrapper.get('[data-testid="project-mcp-row-postgres"]')
        expect(postgresRow.text()).toContain('This project only')
        expect(postgresRow.text()).toContain('Connected')
        expect(postgresRow.text()).toContain('Disconnect')

        await wrapper.get('[data-testid="project-mcp-toggle-github"]').trigger('click')
        await flushPromises()
        expect(mockHttpPatch).toHaveBeenCalledWith('/api/projects/7/mcp-servers/1', {
            enabled: true,
        })

        await wrapper.get('[data-testid="project-mcp-reset-github"]').trigger('click')
        await flushPromises()
        expect(mockHttpDelete).toHaveBeenCalledWith('/api/projects/7/mcp-servers/1')
    })
})

describe('McpServerFormModal', () => {
    it('omits unchanged masked env on edit and submits env when modified', async () => {
        const wrapper = mount(McpServerFormModal, {
            props: {
                open: true,
                mode: 'edit',
                scope: 'global',
                initial: {
                    id: 10,
                    project_id: null,
                    name: 'github',
                    transport: 'stdio',
                    command: 'npx',
                    args: ['-y', 'server-github'],
                    url: null,
                    env: { GITHUB_TOKEN: '••••••••', ENV_REF: '$MY_VAR' },
                    enabled: true,
                    providers: ['claude'],
                    source: 'user',
                },
            },
        })

        expect(wrapper.text()).toContain('Masked secret values are preserved')
        const envInput = wrapper.get('#mcp-env')
        expect((envInput.element as HTMLTextAreaElement).value).toBe(
            'GITHUB_TOKEN=••••••••\nENV_REF=$MY_VAR',
        )

        await wrapper.get('form').trigger('submit')
        const firstEmitted = wrapper.emitted('submit')?.[0]?.[0] as Record<string, unknown>
        expect(firstEmitted).not.toHaveProperty('env')

        await envInput.setValue('GITHUB_TOKEN=••••••••\nNEW_KEY=secret-val')
        await wrapper.get('form').trigger('submit')
        const secondEmitted = wrapper.emitted('submit')?.[1]?.[0] as Record<string, unknown>
        expect(secondEmitted.env).toEqual({
            GITHUB_TOKEN: '••••••••',
            NEW_KEY: 'secret-val',
        })
    })
})
