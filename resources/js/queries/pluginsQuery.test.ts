// @vitest-environment happy-dom
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { defineComponent } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useGlobalPlugins, useProjectPlugins } from './pluginsQuery'

const httpGetMock = vi.fn()
const httpPostMock = vi.fn()

vi.mock('@inertiajs/vue3', () => ({
    useHttp: (initial: Record<string, unknown> = {}) => {
        const instance: Record<string, unknown> = {
            ...initial,
            get: (url: string, opts?: unknown) => httpGetMock(url, opts),
            post: (url: string, opts?: unknown) => httpPostMock(url, { ...instance }, opts),
        }
        return instance
    },
}))

beforeEach(() => {
    httpGetMock.mockReset()
    httpPostMock.mockReset()
})

describe('pluginsQuery', () => {
    it('invalidates cached per-project plugin queries after global plugin mutations', async () => {
        let globalActive = false

        httpGetMock.mockImplementation((url: string) => {
            if (url === '/api/plugins') {
                return Promise.resolve({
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
            if (url === '/api/projects/7/plugins') {
                return Promise.resolve({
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
            return Promise.resolve({ data: [] })
        })

        httpPostMock.mockImplementation((url: string) => {
            if (url === '/api/plugins/jira/activate') {
                globalActive = true
                return Promise.resolve({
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
            return Promise.resolve({ data: null })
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

        const pinia = createPinia()
        mount(Harness, { global: { plugins: [pinia, PiniaColada] } })
        await flushPromises()

        expect(projectApi.plugins.value[0]?.global_active).toBe(false)
        expect(projectApi.plugins.value[0]?.effective_enabled).toBe(false)

        await globalApi.togglePlugin.mutateAsync({ slug: 'jira', active: true })
        await flushPromises()

        expect(projectApi.plugins.value[0]?.global_active).toBe(true)
        expect(projectApi.plugins.value[0]?.effective_enabled).toBe(true)
    })
})
