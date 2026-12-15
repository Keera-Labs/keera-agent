// @vitest-environment happy-dom
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { DEFAULT_GENERAL_SETTINGS } from '@/queries/generalSettingsQuery'
import { useSettingsFormStore } from '@/stores/settingsFormStore'
import GeneralSettingsSection from './GeneralSettingsSection.vue'

const httpGetMock = vi.fn()
const httpPatchMock = vi.fn()
const httpPostMock = vi.fn()

vi.mock('@inertiajs/vue3', () => ({
    useHttp: (initial: Record<string, unknown> = {}) => {
        const instance: Record<string, unknown> = {
            ...initial,
            get: (url: string) => httpGetMock(url),
            patch: (url: string) => httpPatchMock(url, { ...instance }),
            post: (url: string) => httpPostMock(url, { ...instance }),
        }
        return instance
    },
}))

describe('GeneralSettingsSection', () => {
    let pinia: ReturnType<typeof createPinia>

    beforeEach(() => {
        pinia = createPinia()
        setActivePinia(pinia)
        httpGetMock.mockReset()
        httpPatchMock.mockReset()
        httpPostMock.mockReset()

        httpGetMock.mockImplementation((url: string) => {
            if (url === '/api/settings/general') {
                return Promise.resolve({ data: { ...DEFAULT_GENERAL_SETTINGS, app_version: '0.1.0' } })
            }
            if (url === '/api/settings/export') {
                return Promise.resolve({
                    data: {
                        version: 1,
                        exported_at: '2026-12-15T00:00:00Z',
                        settings: { general: DEFAULT_GENERAL_SETTINGS },
                    },
                })
            }
            return Promise.resolve({ data: {} })
        })
    })

    afterEach(() => {
        vi.restoreAllMocks()
    })

    function mountSection() {
        return mount(GeneralSettingsSection, {
            global: {
                plugins: [pinia, PiniaColada],
            },
        })
    }

    it('loads settings, tracks dirty state, and saves through settingsFormStore', async () => {
        const updated = {
            ...DEFAULT_GENERAL_SETTINGS,
            on_launch: 'inbox' as const,
            max_agents_running: 5,
            notification_sound: false,
            default_base_branch: 'develop',
            app_version: '0.1.0',
        }
        httpPatchMock.mockResolvedValue({ data: updated })

        const wrapper = mountSection()
        await flushPromises()

        const formStore = useSettingsFormStore()
        expect(formStore.dirty).toBe(false)

        await wrapper.get('[data-testid="general-launch-inbox"]').trigger('click')
        await wrapper.get('[data-testid="general-max-agents-5"]').trigger('click')
        await wrapper.get('[data-testid="general-notification-sound"]').trigger('click')
        await wrapper.get('[data-testid="general-default-base-branch"]').setValue('develop')

        expect(formStore.dirty).toBe(true)

        await formStore.saveAll()
        await flushPromises()

        expect(httpPatchMock).toHaveBeenCalledWith(
            '/api/settings/general',
            expect.objectContaining({
                on_launch: 'inbox',
                max_agents_running: 5,
                notification_sound: false,
                default_base_branch: 'develop',
            }),
        )
        expect(formStore.dirty).toBe(false)
    })

    it('discards unsaved changes back to server state', async () => {
        const wrapper = mountSection()
        await flushPromises()

        const formStore = useSettingsFormStore()
        await wrapper.get('[data-testid="general-launch-tasks"]').trigger('click')
        expect(formStore.dirty).toBe(true)

        formStore.discardAll()
        await flushPromises()

        expect(formStore.dirty).toBe(false)
        expect(
            wrapper.get('[data-testid="general-launch-last_workspace"]').attributes('aria-checked'),
        ).toBe('true')
    })

    it('exports settings and resets to defaults after confirmation', async () => {
        const createObjectURL = vi.fn(() => 'blob:mock-url')
        const revokeObjectURL = vi.fn()
        vi.stubGlobal('URL', { ...URL, createObjectURL, revokeObjectURL })
        vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})

        httpPostMock.mockResolvedValue({
            data: { general: { ...DEFAULT_GENERAL_SETTINGS, app_version: '0.1.0' } },
        })

        const wrapper = mountSection()
        await flushPromises()

        await wrapper.get('[data-testid="general-export-button"]').trigger('click')
        await flushPromises()
        expect(httpGetMock).toHaveBeenCalledWith('/api/settings/export')
        expect(wrapper.get('[data-testid="general-data-notice"]').text()).toContain('exported')

        await wrapper.get('[data-testid="general-reset-button"]').trigger('click')
        await wrapper.get('[data-testid="general-reset-confirm"]').trigger('click')
        await flushPromises()

        expect(httpPostMock).toHaveBeenCalledWith('/api/settings/reset', expect.any(Object))
        expect(wrapper.get('[data-testid="general-data-notice"]').text()).toContain('reset')
    })

    it('hydrates saved non-default values cleanly when the query resolves after mount', async () => {
        let resolveGeneral!: (value: { data: typeof DEFAULT_GENERAL_SETTINGS }) => void
        const pendingGeneral = new Promise<{ data: typeof DEFAULT_GENERAL_SETTINGS }>(resolve => {
            resolveGeneral = resolve
        })

        httpGetMock.mockImplementation((url: string) => {
            if (url === '/api/settings/general') {
                return pendingGeneral
            }
            return Promise.resolve({ data: {} })
        })

        const wrapper = mountSection()
        const formStore = useSettingsFormStore()
        expect(formStore.dirty).toBe(false)

        resolveGeneral({
            data: {
                on_launch: 'inbox',
                restore_sessions: false,
                max_agents_running: 8,
                on_agent_question: 'continue_30m',
                idle_stop_minutes: '15',
                notify_on: {
                    agent_asks: false,
                    task_done: false,
                    task_failed: true,
                    pr_ready: true,
                },
                notification_sound: false,
                projects_folder: '~/work',
                default_base_branch: 'develop',
                auto_clean_worktrees: false,
                app_version: '0.2.0',
            },
        })
        await flushPromises()

        expect(formStore.dirty).toBe(false)
        expect(wrapper.get('[data-testid="general-launch-inbox"]').attributes('aria-checked')).toBe(
            'true',
        )
        expect(
            wrapper.get('[data-testid="general-restore-sessions"]').attributes('aria-checked'),
        ).toBe('false')
        expect(wrapper.get('[data-testid="general-max-agents-8"]').attributes('aria-checked')).toBe(
            'true',
        )
        expect(
            wrapper.get('[data-testid="general-on-ask-continue_30m"]').attributes('aria-checked'),
        ).toBe('true')
        expect(
            wrapper.get('[data-testid="general-idle-stop-15"]').attributes('aria-checked'),
        ).toBe('true')
        expect(
            wrapper.get('[data-testid="general-notify-pr_ready"]').attributes('aria-pressed'),
        ).toBe('true')
        expect(
            wrapper.get('[data-testid="general-notification-sound"]').attributes('aria-checked'),
        ).toBe('false')
        expect(
            (wrapper.get('[data-testid="general-projects-folder"]').element as HTMLInputElement)
                .value,
        ).toBe('~/work')
        expect(
            (wrapper.get('[data-testid="general-default-base-branch"]').element as HTMLInputElement)
                .value,
        ).toBe('develop')
        expect(
            wrapper.get('[data-testid="general-auto-clean-worktrees"]').attributes('aria-checked'),
        ).toBe('false')
    })
})
