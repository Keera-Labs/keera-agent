// @vitest-environment happy-dom
import { http } from '@inertiajs/vue3'
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent } from 'vue'
import { useScopedAgentTemplates } from './agentTemplatesQuery'
import { useGeneralSettings } from './generalSettingsQuery'
import { updateGlobalSettings } from './globalSettingsQuery'
import { useGlobalMcpServers, useProjectMcpServers } from './mcpServersQuery'
import { useScopedPermissions } from './permissionsQuery'
import { useWorkflowMutations } from './workflowsQuery'

const requestMock = vi.fn()
const originalClient = http.getClient()
let wrapper: VueWrapper | undefined

function jsonResponse(body: unknown, status = 200) {
    return { status, data: JSON.stringify(body), headers: {} }
}

beforeEach(() => {
    requestMock.mockReset()
    http.setClient({ request: requestMock })
})

afterEach(() => {
    wrapper?.unmount()
    wrapper = undefined
    http.setClient(originalClient)
})

describe('Settings queries real useHttp serialization', () => {
    it('serializes workflow, mcp, general, global-settings, agent-template, and permission mutations', async () => {
        const sent: Array<{ method: string; url: string; body: unknown }> = []

        requestMock.mockImplementation(async (req: { method: string; url: string; data?: string }) => {
            const body = typeof req.data === 'string' && req.data ? JSON.parse(req.data) : undefined
            if (req.method !== 'get') {
                sent.push({ method: req.method, url: req.url, body })
            }
            if (req.url.startsWith('/api/workflows')) {
                return jsonResponse({
                    data: {
                        id: 1,
                        attributes: {
                            slug: 'full',
                            name: 'Full review',
                            description: '',
                            is_builtin: true,
                            is_default: true,
                            steps: [],
                        },
                    },
                })
            }
            if (req.url.startsWith('/api/mcp-servers') || req.url.includes('/mcp-servers')) {
                if (req.method === 'get') {
                    return jsonResponse({ data: [] })
                }
                return jsonResponse({
                    data: {
                        id: 1,
                        attributes: {
                            name: 'github',
                            transport: 'stdio',
                            command: 'npx',
                            args: [],
                            url: null,
                            env: {},
                            enabled: false,
                            providers: ['claude'],
                            scope: 'global',
                            project_id: null,
                        },
                    },
                })
            }
            if (req.url === '/api/settings/general') {
                return jsonResponse({ data: { restore_sessions: false } })
            }
            if (req.url === '/api/global-settings') {
                return jsonResponse({ max_agents_per_project: 12 })
            }
            if (req.url.startsWith('/api/agent-templates')) {
                return jsonResponse({ id: 1, name: 'PM', complexity: 'hard' })
            }
            if (req.url === '/api/default-permissions') {
                return jsonResponse({ allow: ['Bash(git:*)'], deny: [] })
            }
            return jsonResponse({ data: [] })
        })

        let wfApi!: ReturnType<typeof useWorkflowMutations>
        let mcpApi!: ReturnType<typeof useGlobalMcpServers>
        let projMcpApi!: ReturnType<typeof useProjectMcpServers>
        let generalApi!: ReturnType<typeof useGeneralSettings>
        let templatesApi!: ReturnType<typeof useScopedAgentTemplates>
        let permsApi!: ReturnType<typeof useScopedPermissions>

        const Harness = defineComponent({
            setup() {
                wfApi = useWorkflowMutations()
                mcpApi = useGlobalMcpServers()
                projMcpApi = useProjectMcpServers(() => 7)
                generalApi = useGeneralSettings()
                templatesApi = useScopedAgentTemplates(() => null)
                permsApi = useScopedPermissions(() => null)
                return () => null
            },
        })

        wrapper = mount(Harness, { global: { plugins: [createPinia(), PiniaColada] } })
        await flushPromises()

        await wfApi.updateWorkflow(1, { name: 'Updated Full' })
        await mcpApi.updateServer.mutateAsync({ id: 1, payload: { enabled: false } })
        await projMcpApi.updateServer.mutateAsync({ serverId: 1, payload: { enabled: false } })
        await generalApi.save({ restore_sessions: false })
        await updateGlobalSettings({ max_agents_per_project: 12 })
        await templatesApi.updateTemplate.mutateAsync({ id: 1, payload: { complexity: 'hard' } })
        await permsApi.updatePermissions.mutateAsync({ allow: ['Bash(git:*)'], deny: [] })

        expect(sent).toEqual([
            { method: 'patch', url: '/api/workflows/1', body: { name: 'Updated Full' } },
            { method: 'patch', url: '/api/mcp-servers/1', body: { enabled: false } },
            { method: 'patch', url: '/api/projects/7/mcp-servers/1', body: { enabled: false } },
            { method: 'patch', url: '/api/settings/general', body: { restore_sessions: false } },
            { method: 'patch', url: '/api/global-settings', body: { max_agents_per_project: 12 } },
            { method: 'patch', url: '/api/agent-templates/1', body: { complexity: 'hard' } },
            { method: 'patch', url: '/api/default-permissions', body: { allow: ['Bash(git:*)'], deny: [] } },
        ])
    })
})
