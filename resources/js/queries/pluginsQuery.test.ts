// @vitest-environment happy-dom
import { http } from '@inertiajs/vue3'
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent } from 'vue'
import { useGlobalPlugins, useProjectPlugins } from './pluginsQuery'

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

describe('pluginsQuery', () => {
    it('invalidates cached per-project plugin queries after global plugin mutations', async () => {
        let globalActive = false

        requestMock.mockImplementation(async (req: { method: string; url: string }) => {
            if (req.method === 'get' && req.url === '/api/plugins') {
                return jsonResponse({
                    data: [
                        {
                            slug: 'jira',
                            name: 'Jira',
                            description: null,
                            version: '0.1.0',
                            path: '/app/plugins/jira',
                            source: 'builtin',
                            config: {},
                            config_schema: [],
                            active: globalActive,
                        },
                    ],
                })
            }
            if (req.method === 'get' && req.url === '/api/projects/7/plugins') {
                return jsonResponse({
                    data: [
                        {
                            slug: 'jira',
                            name: 'Jira',
                            description: null,
                            version: '0.1.0',
                            path: '/app/plugins/jira',
                            source: 'builtin',
                            config_schema: [],
                            global_active: globalActive,
                            enabled: null,
                            effective_enabled: globalActive,
                            config: {},
                        },
                    ],
                })
            }
            if (req.method === 'post' && req.url === '/api/plugins/jira/activate') {
                globalActive = true
                return jsonResponse({
                    data: {
                        slug: 'jira',
                        name: 'Jira',
                        description: null,
                        version: '0.1.0',
                        path: '/app/plugins/jira',
                        source: 'builtin',
                        config: {},
                        config_schema: [],
                        active: true,
                    },
                })
            }
            return jsonResponse({ data: [] })
        })

        let globalApi!: ReturnType<typeof useGlobalPlugins>
        let projectApi!: ReturnType<typeof useProjectPlugins>

        const Harness = defineComponent({
            setup() {
                globalApi = useGlobalPlugins()
                projectApi = useProjectPlugins(() => 7)
                return () => null
            },
        })

        wrapper = mount(Harness, { global: { plugins: [createPinia(), PiniaColada] } })
        await flushPromises()

        expect(projectApi.plugins.value[0]?.global_active).toBe(false)
        expect(projectApi.plugins.value[0]?.effective_enabled).toBe(false)

        await globalApi.togglePlugin.mutateAsync({ slug: 'jira', active: true })
        await flushPromises()

        expect(projectApi.plugins.value[0]?.global_active).toBe(true)
        expect(projectApi.plugins.value[0]?.effective_enabled).toBe(true)
    })

    it('serializes enabled-only, config-only, and combined PATCH bodies with real useHttp', async () => {
        const patchPayloads: Record<string, unknown>[] = []

        requestMock.mockImplementation(async (req: { method: string; url: string; data?: string }) => {
            if (req.method === 'get' && req.url === '/api/projects/7/plugins') {
                return jsonResponse({
                    data: [
                        {
                            slug: 'jira',
                            name: 'Jira',
                            description: null,
                            version: '0.1.0',
                            path: '/app/plugins/jira',
                            source: 'builtin',
                            config_schema: [],
                            global_active: true,
                            enabled: null,
                            effective_enabled: true,
                            config: {},
                        },
                    ],
                })
            }
            if (req.method === 'patch' && req.url === '/api/projects/7/plugins/jira') {
                const parsed = typeof req.data === 'string' ? JSON.parse(req.data) : {}
                patchPayloads.push(parsed)
                return jsonResponse({
                    data: {
                        slug: 'jira',
                        name: 'Jira',
                        description: null,
                        version: '0.1.0',
                        path: '/app/plugins/jira',
                        source: 'builtin',
                        config_schema: [],
                        global_active: true,
                        enabled: 'enabled' in parsed ? parsed.enabled : null,
                        effective_enabled: 'enabled' in parsed ? Boolean(parsed.enabled) : true,
                        config: 'config' in parsed ? parsed.config : {},
                    },
                })
            }
            return jsonResponse({ data: [] })
        })

        let projectApi!: ReturnType<typeof useProjectPlugins>
        const Harness = defineComponent({
            setup() {
                projectApi = useProjectPlugins(() => 7)
                return () => null
            },
        })

        wrapper = mount(Harness, { global: { plugins: [createPinia(), PiniaColada] } })
        await flushPromises()

        await projectApi.updatePlugin.mutateAsync({
            slug: 'jira',
            payload: { enabled: false },
        })
        await projectApi.updatePlugin.mutateAsync({
            slug: 'jira',
            payload: { config: { project_key: 'SAL', sync_tasks: true } },
        })
        await projectApi.updatePlugin.mutateAsync({
            slug: 'jira',
            payload: { enabled: true, config: { project_key: 'OPS' } },
        })

        expect(patchPayloads).toEqual([
            { enabled: false },
            { config: { project_key: 'SAL', sync_tasks: true } },
            { enabled: true, config: { project_key: 'OPS' } },
        ])
    })
})
