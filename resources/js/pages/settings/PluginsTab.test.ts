// @vitest-environment happy-dom
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import PluginsTab from './PluginsTab.vue'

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

const plugin = (overrides = {}) => ({
    slug: 'jira',
    name: 'Jira',
    description: 'Search, update and log work on Jira issues.',
    version: '0.1.0',
    path: '/app/plugins/jira',
    source: 'builtin',
    config: {},
    config_schema: [],
    active: false,
    ...overrides,
})

function mountTab() {
    const pinia = createPinia()
    return mount(PluginsTab, {
        global: { plugins: [pinia, PiniaColada] },
    })
}

beforeEach(() => {
    httpGetMock.mockReset()
    httpPostMock.mockReset()
})

describe('PluginsTab', () => {
    it('shows discovered built-in plugins', async () => {
        httpGetMock.mockResolvedValue({ data: [plugin()] })
        const w = mountTab()
        await flushPromises()

        expect(w.text()).toContain('Jira')
        expect(w.text()).toContain('v0.1.0')
        expect(w.text()).toContain('Off')
    })

    it('shows the empty state when no plugins exist', async () => {
        httpGetMock.mockResolvedValue({ data: [] })
        const w = mountTab()
        await flushPromises()

        expect(w.text()).toContain('No plugins discovered.')
    })

    it('activates a plugin through the API', async () => {
        let items = [plugin()]
        httpGetMock.mockImplementation(() => Promise.resolve({ data: items }))
        httpPostMock.mockImplementation((url: string) => {
            if (url === '/api/plugins/jira/activate') {
                items = [plugin({ active: true })]
                return Promise.resolve({ data: items[0] })
            }
            return Promise.resolve({ data: null })
        })

        const w = mountTab()
        await flushPromises()

        await w.get('button[role="switch"]').trigger('click')
        await flushPromises()

        expect(httpPostMock).toHaveBeenCalledWith('/api/plugins/jira/activate', expect.any(Object), expect.any(Object))
        expect(w.text()).toContain('On')
        expect(w.get('button[role="switch"]').attributes('aria-checked')).toBe('true')
    })

    it('registers and uninstalls a custom plugin', async () => {
        let items = [plugin()]
        httpGetMock.mockImplementation(() => Promise.resolve({ data: items }))
        httpPostMock.mockImplementation((url: string, body: Record<string, unknown>) => {
            if (url === '/api/plugins') {
                const custom = plugin({
                    slug: 'local-ext',
                    name: 'Local Ext',
                    source: 'custom',
                    path: String(body.path),
                })
                items = [...items, custom]
                return Promise.resolve({ data: custom })
            }
            if (url === '/api/plugins/local-ext/uninstall') {
                items = items.filter(p => p.slug !== 'local-ext')
                return Promise.resolve({ data: plugin({ slug: 'local-ext', source: 'custom' }) })
            }
            return Promise.resolve({ data: null })
        })

        const w = mountTab()
        await flushPromises()

        await w.get('[data-testid="add-custom-plugin-btn"]').trigger('click')
        await w.get('[data-testid="custom-plugin-path-input"]').setValue('/tmp/my-custom-plugin')
        await w.get('[data-testid="add-custom-plugin-form"]').trigger('submit')
        await flushPromises()

        expect(httpPostMock).toHaveBeenCalledWith(
            '/api/plugins',
            expect.objectContaining({ path: '/tmp/my-custom-plugin' }),
            expect.any(Object),
        )
        expect(w.text()).toContain('Local Ext')
        expect(w.text()).toContain('Custom')

        await w.get('[data-testid="uninstall-plugin-local-ext"]').trigger('click')
        await flushPromises()

        expect(httpPostMock).toHaveBeenCalledWith('/api/plugins/local-ext/uninstall', expect.any(Object), expect.any(Object))
        expect(w.text()).not.toContain('Local Ext')
    })

    it('reports an error when registration fails', async () => {
        httpGetMock.mockResolvedValue({ data: [plugin()] })
        httpPostMock.mockImplementation((_url: string, _body: unknown, opts?: { onError?: (err: unknown) => void }) => {
            opts?.onError?.({ error: 'Plugin path must point to an existing directory.' })
            return Promise.resolve(undefined)
        })

        const w = mountTab()
        await flushPromises()

        await w.get('[data-testid="add-custom-plugin-btn"]').trigger('click')
        await w.get('[data-testid="custom-plugin-path-input"]').setValue('/bad/path')
        await w.get('[data-testid="add-custom-plugin-form"]').trigger('submit')
        await flushPromises()

        expect(w.get('[data-testid="plugins-error"]').text()).toContain(
            'Plugin path must point to an existing directory.',
        )
    })
})
