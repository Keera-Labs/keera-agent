// @vitest-environment happy-dom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { reactive } from 'vue'
import ProvidersTab from './ProvidersTab.vue'
import { mockHttp } from '@/utils/mockHttp'

const { reload, globalSettings } = vi.hoisted(() => ({
    reload: vi.fn(),
    globalSettings: {} as Record<string, unknown>,
}))

function resetGlobalSettings() {
    Object.assign(globalSettings, {
        providers: [{ slug: 'codex', name: 'Codex', models: ['gpt-a', 'gpt-b'], thinking_levels: ['low', 'high'] }],
        default_provider: 'codex',
        enforce_default_provider: false,
        provider_distribution: 'default',
        distribution_providers: ['codex'],
        complexity_models: { codex: { easy: 'gpt-a', medium: 'gpt-b', hard: 'gpt-b' } },
        complexity_thinking_levels: { codex: { easy: null, medium: 'low', hard: null } },
    })
}
resetGlobalSettings()

vi.mock('@inertiajs/vue3', async importOriginal => ({
    ...await importOriginal<typeof import('@inertiajs/vue3')>(),
    usePage: () => reactive({ props: { global_settings: globalSettings } }),
    router: { reload },
}))

afterEach(() => {
    vi.unstubAllGlobals()
    resetGlobalSettings()
})

describe('ProvidersTab', () => {
    it('saves models, enforcement and complexity tiers, then reloads global settings', async () => {
        const fetchMock = vi.fn((_url: string, init?: RequestInit) => {
            const body = JSON.parse(init?.body as string)
            return Promise.resolve({
                ok: true,
                json: () => Promise.resolve({ ...body, provider_models: body.provider_models }),
            })
        })
        mockHttp(fetchMock)
        const w = mount(ProvidersTab)

        await w.get('button[aria-label="Enforce default provider"]').trigger('click')
        await w.get('button[aria-label="Remove gpt-b"]').trigger('click')
        await w.findAll('button').find(b => b.text() === '+ Add model')!.trigger('click')
        await w.get('input[aria-label="Codex model 2"]').setValue('  gpt-c  ')
        await w.findAll('button').find(b => b.text() === 'Save provider settings')!.trigger('click')
        await flushPromises()

        const [url, init] = fetchMock.mock.calls[0]
        expect(url).toBe('/api/global-settings')
        expect(JSON.parse(init?.body as string)).toEqual({
            provider_models: { codex: ['gpt-a', 'gpt-c'] },
            default_provider: 'codex',
            enforce_default_provider: true,
            provider_distribution: 'default',
            distribution_providers: ['codex'],
            // gpt-b was removed, so tiers pointing at it fall back to the first remaining model.
            complexity_models: { codex: { easy: 'gpt-a', medium: 'gpt-a', hard: 'gpt-a' } },
            complexity_thinking_levels: { codex: { easy: null, medium: 'low', hard: null } },
        })
        expect(reload).toHaveBeenCalledWith({ only: ['global_settings'] })
        expect(w.text()).toContain('Saved ✓')
    })

    it('loads saved thinking levels and saves the level chosen next to each model', async () => {
        const fetchMock = vi.fn((_url: string, init?: RequestInit) => Promise.resolve({
            ok: true,
            json: () => Promise.resolve(JSON.parse(init?.body as string)),
        }))
        mockHttp(fetchMock)
        const w = mount(ProvidersTab)

        const medium = w.get<HTMLSelectElement>('select[aria-label="Codex Medium thinking level"]')
        expect(medium.element.value).toBe('low')
        expect(medium.findAll('option').map(o => o.element.value)).toEqual(['', 'low', 'high'])

        await w.get('select[aria-label="Codex Complex / Hard thinking level"]').setValue('high')
        await medium.setValue('')
        await w.findAll('button').find(b => b.text() === 'Save provider settings')!.trigger('click')
        await flushPromises()

        expect(JSON.parse(fetchMock.mock.calls[0][1]?.body as string).complexity_thinking_levels).toEqual({
            codex: { easy: null, medium: null, hard: 'high' },
        })
    })

    it('keeps a saved gemini default provider when saving', async () => {
        Object.assign(globalSettings, {
            providers: [
                { slug: 'codex', name: 'Codex', models: ['gpt-a'] },
                { slug: 'gemini', name: 'Gemini CLI', models: ['gemini-a'] },
            ],
            default_provider: 'gemini',
            complexity_models: {},
            complexity_thinking_levels: {},
        })
        const fetchMock = vi.fn((_url: string, init?: RequestInit) => Promise.resolve({
            ok: true,
            json: () => Promise.resolve(JSON.parse(init?.body as string)),
        }))
        mockHttp(fetchMock)
        const w = mount(ProvidersTab)

        expect((w.get('select[aria-label="Default provider"]').element as HTMLSelectElement).value).toBe('gemini')
        await w.findAll('button').find(b => b.text() === 'Save provider settings')!.trigger('click')
        await flushPromises()

        expect(JSON.parse(fetchMock.mock.calls[0][1]?.body as string).default_provider).toBe('gemini')
    })

    it('saves even distribution across the checked providers', async () => {
        Object.assign(globalSettings, {
            providers: [
                { slug: 'codex', name: 'Codex', models: ['gpt-a'] },
                { slug: 'claude', name: 'Claude', models: ['claude-a'] },
                { slug: 'gemini', name: 'Gemini CLI', models: ['gemini-a'] },
            ],
            distribution_providers: ['codex', 'claude', 'gemini'],
            complexity_models: {},
            complexity_thinking_levels: {},
        })
        const fetchMock = vi.fn((_url: string, init?: RequestInit) => Promise.resolve({
            ok: true,
            json: () => Promise.resolve(JSON.parse(init?.body as string)),
        }))
        mockHttp(fetchMock)
        const w = mount(ProvidersTab)

        expect(w.find('input[aria-label="Distribute to Codex"]').exists()).toBe(false)
        await w.get('input[aria-label="Distribute evenly"]').setValue(true)
        await w.get('input[aria-label="Distribute to Claude"]').trigger('change')
        await w.findAll('button').find(b => b.text() === 'Save provider settings')!.trigger('click')
        await flushPromises()

        const body = JSON.parse(fetchMock.mock.calls[0][1]?.body as string)
        expect(body.provider_distribution).toBe('even')
        expect(body.distribution_providers).toEqual(['codex', 'gemini'])
    })

    it('blocks saving even distribution with no provider checked', async () => {
        const fetchMock = vi.fn()
        mockHttp(fetchMock)
        const w = mount(ProvidersTab)

        await w.get('input[aria-label="Distribute evenly"]').setValue(true)
        await w.get('input[aria-label="Distribute to Codex"]').trigger('change')
        await w.findAll('button').find(b => b.text() === 'Save provider settings')!.trigger('click')
        await flushPromises()

        expect(fetchMock).not.toHaveBeenCalled()
        expect(w.text()).toContain('Select at least one provider')
    })

    it('shows the server error when saving fails', async () => {
        mockHttp(vi.fn(() => Promise.resolve({ ok: false, json: () => Promise.resolve({ error: 'Nope' }) })))
        const w = mount(ProvidersTab)

        await w.findAll('button').find(b => b.text() === 'Save provider settings')!.trigger('click')
        await flushPromises()

        expect(w.text()).toContain('Nope')
    })
})
