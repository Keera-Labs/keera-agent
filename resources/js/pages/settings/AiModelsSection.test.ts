// @vitest-environment happy-dom
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { reactive } from 'vue'
import { useAppLayoutStore } from '@/stores/appLayoutStore'
import { useSettingsFormStore } from '@/stores/settingsFormStore'
import AiModelsSection from './AiModelsSection.vue'

const { reload, httpGetMock, httpPatchMock, httpPostMock, globalSettings } = vi.hoisted(() => ({
    reload: vi.fn(),
    httpGetMock: vi.fn(),
    httpPatchMock: vi.fn(),
    httpPostMock: vi.fn(),
    globalSettings: {} as Record<string, unknown>,
}))

function resetGlobalSettings() {
    Object.assign(globalSettings, {
        max_agents_per_project: 4,
        providers: [
            {
                slug: 'codex',
                name: 'Codex',
                models: ['gpt-5.6-luna', 'gpt-5.6-terra'],
                thinking_levels: ['low', 'medium', 'high'],
                enabled: true,
                config_dir: '~/.codex',
                default_config_dir: '~/.codex',
                cli_available: true,
                cli_binary: 'codex',
                cli_status: 'Connected · codex CLI found',
            },
            {
                slug: 'claude',
                name: 'Claude',
                models: ['claude-sonnet-5', 'claude-opus-5'],
                thinking_levels: ['low', 'medium', 'high'],
                enabled: true,
                config_dir: '~/.claude',
                default_config_dir: '~/.claude',
                cli_available: true,
                cli_binary: 'claude',
                cli_status: 'Connected · Claude Code CLI found',
            },
            {
                slug: 'gemini',
                name: 'Gemini CLI',
                models: ['gemini-3.8-flash'],
                thinking_levels: ['low', 'high'],
                enabled: true,
                config_dir: '~/.gemini',
                default_config_dir: '~/.gemini',
                cli_available: false,
                cli_binary: null,
                cli_status: 'Not installed · gemini CLI not found',
            },
        ],
        provider_models: {
            codex: ['gpt-5.6-luna', 'gpt-5.6-terra'],
            claude: ['claude-sonnet-5', 'claude-opus-5'],
            gemini: ['gemini-3.8-flash'],
        },
        default_provider: 'claude',
        enforce_default_provider: false,
        provider_distribution: 'default',
        distribution_providers: ['codex', 'claude', 'gemini'],
        provider_enabled: { codex: true, claude: true, gemini: true },
        provider_config_dirs: { codex: '~/.codex', claude: '~/.claude', gemini: '~/.gemini' },
        claude_separate_config_per_agent: false,
        complexity_models: {
            codex: { easy: 'gpt-5.6-luna', medium: 'gpt-5.6-terra', hard: 'gpt-5.6-terra' },
            claude: { easy: 'claude-sonnet-5', medium: 'claude-opus-5', hard: 'claude-opus-5' },
            gemini: { easy: 'gemini-3.8-flash', medium: 'gemini-3.8-flash', hard: 'gemini-3.8-flash' },
        },
        complexity_thinking_levels: {
            codex: { easy: null, medium: 'medium', hard: 'high' },
            claude: { easy: 'low', medium: 'medium', hard: 'high' },
            gemini: { easy: null, medium: null, hard: null },
        },
    })
}

vi.mock('@inertiajs/vue3', () => ({
    usePage: () => reactive({ props: { global_settings: globalSettings } }),
    router: { reload },
    useHttp: (initial: Record<string, unknown> = {}) => {
        const instance: Record<string, unknown> = {
            ...initial,
            get: (url: string, opts?: unknown) => httpGetMock(url, opts),
            patch: (url: string, opts?: unknown) => httpPatchMock(url, { ...instance }, opts),
            post: (url: string, opts?: unknown) => httpPostMock(url, { ...instance }, opts),
        }
        return instance
    },
}))

function mountSection() {
    const pinia = createPinia()
    const wrapper = mount(AiModelsSection, {
        global: { plugins: [pinia, PiniaColada] },
    })
    return {
        wrapper,
        formStore: useSettingsFormStore(pinia),
        layout: useAppLayoutStore(pinia),
    }
}

beforeEach(() => {
    resetGlobalSettings()
    reload.mockReset()
    httpGetMock.mockReset()
    httpPatchMock.mockReset()
    httpPostMock.mockReset()

    httpGetMock.mockImplementation((url: string) => {
        if (url === '/api/global-settings') return Promise.resolve({ ...globalSettings })
        if (url === '/api/settings/remote-control') {
            return Promise.resolve({
                data: { attributes: { enabled: false, path: '~/.claude.json' } },
            })
        }
        return Promise.resolve({})
    })

    httpPatchMock.mockImplementation((url: string, payload: Record<string, unknown>) => {
        const { get: _g, patch: _p, post: _po, ...body } = payload
        if (url === '/api/global-settings') {
            return Promise.resolve({ ...globalSettings, ...body })
        }
        if (url === '/api/settings/remote-control') {
            return Promise.resolve({
                data: { attributes: { enabled: Boolean(body.enabled), path: '~/.claude.json' } },
            })
        }
        return Promise.resolve({})
    })

    httpPostMock.mockResolvedValue({ data: { opened: '/Users/dev/.claude' } })
})

afterEach(() => {
    vi.clearAllMocks()
})

describe('AiModelsSection', () => {
    it('renders defaults, CLI statuses, and registers with settingsFormStore', async () => {
        const { wrapper, formStore } = mountSection()
        await flushPromises()

        expect(wrapper.text()).toContain('AI Models')
        expect(wrapper.get('[data-testid="max-agents-value"]').text()).toBe('4')
        expect(wrapper.get('[data-testid="provider-cli-status-claude"]').text()).toContain(
            'Connected · Claude Code CLI found',
        )
        expect(wrapper.get('[data-testid="provider-cli-status-gemini"]').text()).toContain(
            'Not installed · gemini CLI not found',
        )
        expect(formStore.dirty).toBe(false)
    })

    it('updates defaults, provider config, models, and saves via shared formStore', async () => {
        const { wrapper, formStore } = mountSection()
        await flushPromises()

        await wrapper.get('[data-testid="enforce-default-provider"]').trigger('click')
        await wrapper.get('[data-testid="distribution-auto"]').trigger('click')
        await wrapper.get('[data-testid="max-agents-inc"]').trigger('click')
        await wrapper.get('[data-testid="provider-enabled-gemini"]').trigger('click')
        await wrapper.get('[data-testid="provider-config-dir-claude"]').setValue('~/.claude-work')
        await wrapper.get('[data-testid="claude-separate-config"]').trigger('click')
        await wrapper.get('[data-testid="add-model-input-claude"]').setValue('claude-fable-5')
        await wrapper.get('[data-testid="add-model-submit-claude"]').trigger('click')

        expect(formStore.dirty).toBe(true)

        await formStore.saveAll()
        await flushPromises()

        const patchCall = httpPatchMock.mock.calls.find(([url]) => url === '/api/global-settings')
        expect(patchCall).toBeTruthy()
        const sent = patchCall![1] as Record<string, unknown>
        expect(sent.max_agents_per_project).toBe(5)
        expect(sent.enforce_default_provider).toBe(true)
        expect(sent.provider_distribution).toBe('auto')
        expect(sent.provider_enabled).toEqual({ codex: true, claude: true, gemini: false })
        expect(sent.provider_config_dirs).toEqual({
            codex: '~/.codex',
            claude: '~/.claude-work',
            gemini: '~/.gemini',
        })
        expect(sent.claude_separate_config_per_agent).toBe(true)
        expect((sent.provider_models as Record<string, string[]>).claude).toContain('claude-fable-5')
        expect(reload).toHaveBeenCalledWith({ only: ['global_settings'] })
        expect(formStore.dirty).toBe(false)
    })

    it('discards unsaved changes cleanly', async () => {
        const { wrapper, formStore } = mountSection()
        await flushPromises()

        await wrapper.get('[data-testid="max-agents-inc"]').trigger('click')
        expect(wrapper.get('[data-testid="max-agents-value"]').text()).toBe('5')
        expect(formStore.dirty).toBe(true)

        formStore.discardAll()
        await flushPromises()

        expect(wrapper.get('[data-testid="max-agents-value"]').text()).toBe('4')
        expect(formStore.dirty).toBe(false)
    })

    it('opens config folder and navigates to MCP section from Claude card', async () => {
        const { wrapper, layout } = mountSection()
        await flushPromises()

        await wrapper.get('[data-testid="provider-open-dir-claude"]').trigger('click')
        await flushPromises()

        expect(httpPostMock).toHaveBeenCalledWith(
            '/api/settings/open-directory',
            expect.objectContaining({ path: '~/.claude' }),
            expect.anything(),
        )

        await wrapper.get('[data-testid="claude-go-to-mcp"]').trigger('click')
        expect(layout.settingsSection).toBe('mcp')
    })

    it('reconciles complexity models when removing a model and updates thinking level', async () => {
        const { wrapper, formStore } = mountSection()
        await flushPromises()

        await wrapper.get('button[aria-label="Remove claude-opus-5"]').trigger('click')
        await wrapper.get('select[aria-label="Claude Hard thinking level"]').setValue('low')
        await formStore.saveAll()
        await flushPromises()

        const patchCall = httpPatchMock.mock.calls.find(([url]) => url === '/api/global-settings')
        const sent = patchCall![1] as Record<string, unknown>
        expect((sent.complexity_models as Record<string, Record<string, string>>).claude).toEqual({
            easy: 'claude-sonnet-5',
            medium: 'claude-sonnet-5',
            hard: 'claude-sonnet-5',
        })
        expect(
            (sent.complexity_thinking_levels as Record<string, Record<string, string | null>>).claude,
        ).toEqual({
            easy: 'low',
            medium: 'medium',
            hard: 'low',
        })
    })

    it('keeps the default provider enabled with a solid ON toggle even if stale data marks it disabled', async () => {
        globalSettings.default_provider = 'codex'
        globalSettings.provider_enabled = { codex: false, claude: true, gemini: true }
        const { wrapper } = await mountSection()

        const codexSwitch = wrapper.get('[data-testid="provider-enabled-codex"]')
        expect(codexSwitch.attributes('aria-checked')).toBe('true')
        expect(codexSwitch.attributes('disabled')).toBeDefined()
        expect(codexSwitch.classes()).toContain('bg-[#1F1F1E]')
        expect(codexSwitch.classes()).not.toContain('opacity-50')
    })
})
