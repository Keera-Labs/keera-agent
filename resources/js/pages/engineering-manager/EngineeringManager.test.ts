// @vitest-environment happy-dom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { PiniaColada } from '@pinia/colada'
import { createPinia } from 'pinia'
import { reactive } from 'vue'
import ModalLayer from '@/layouts/ModalLayer.vue'
import EngineeringManagerPage from '@/pages/EngineeringManager.vue'
import { useAppLayoutStore } from '@/stores/appLayoutStore'

const page = reactive<{ component: string; props: Record<string, unknown> }>({
    component: 'EngineeringManager',
    props: {
        global_settings: {
            providers: [
                {
                    slug: 'claude',
                    name: 'Claude',
                    models: ['claude-sonnet-5', 'claude-opus-5'],
                    thinking_levels: ['low', 'medium', 'high'],
                },
                {
                    slug: 'codex',
                    name: 'Codex',
                    models: ['gpt-5.6-luna', 'gpt-5.6-sol'],
                    thinking_levels: ['low', 'high'],
                },
            ],
        },
    },
})

const getMock = vi.fn()
const patchMock = vi.fn()
const postMock = vi.fn()

vi.mock('@inertiajs/vue3', () => ({
    usePage: () => page,
    router: { visit: vi.fn(), on: vi.fn(() => () => {}) },
    useHttp: (initial: Record<string, unknown> = {}) => {
        const state: Record<string, unknown> = { ...initial }
        let transformer: ((data: Record<string, unknown>) => Record<string, unknown>) | null = null
        const instance = Object.assign(state, {
            transform(fn: (data: Record<string, unknown>) => Record<string, unknown>) {
                transformer = fn
                return instance
            },
            get: (url: string) => getMock(url),
            patch: (url: string) => {
                const payload = transformer ? transformer({ ...state }) : { ...state }
                transformer = null
                return patchMock(url, payload)
            },
            post: (url: string) => postMock(url),
        })
        return instance
    },
}))

vi.mock('@xterm/xterm', () => ({
    Terminal: class {
        cols = 80
        rows = 24
        element: HTMLElement | null = null
        options = { fontFamily: '', fontSize: 16 }
        loadAddon() {}
        open(el: HTMLElement) {
            this.element = document.createElement('div')
            el.appendChild(this.element)
        }
        write() {}
        onData() {}
        onResize() {}
        focus() {}
        attachCustomKeyEventHandler() {}
        dispose() {
            this.element?.remove()
            this.element = null
        }
    },
}))

vi.mock('@xterm/addon-fit', () => ({
    FitAddon: class {
        fit() {}
    },
}))

let currentEm = {
    data: {
        id: '99',
        type: 'engineering_manager',
        attributes: {
            id: 99,
            name: 'Engineering Manager',
            agent_type: 'engineering_manager',
            provider: 'claude',
            model: 'claude-sonnet-5',
            thinking_level: 'medium',
            working_directory: '~/keera-em',
            system_prompt: 'Keep notes in MEMORY.md',
            status: 'idle',
            attention_kind: null,
            attention_prompt: null,
            dangerously_skip_permissions: true,
            has_session: false,
            session_id: null,
            is_live: false,
            updated_at: null,
        },
    },
}

let wrapper: VueWrapper | undefined
let wsUrls: string[] = []

async function mountPage() {
    const pinia = createPinia()
    wrapper = mount(
        {
            components: { EngineeringManagerPage, ModalLayer },
            template: '<EngineeringManagerPage /><ModalLayer />',
        },
        {
            attachTo: document.body,
            global: { plugins: [pinia, PiniaColada] },
        },
    )
    await flushPromises()
    return wrapper
}

beforeEach(() => {
    wsUrls = []
    getMock.mockReset()
    patchMock.mockReset()
    postMock.mockReset()
    getMock.mockResolvedValue(currentEm)
    patchMock.mockImplementation((_url, payload) => Promise.resolve({
        data: {
            id: '99',
            type: 'engineering_manager',
            attributes: {
                ...currentEm.data.attributes,
                ...payload,
            },
        },
    }))
    postMock.mockResolvedValue(currentEm)
    vi.stubGlobal('WebSocket', class {
        readyState = 1
        binaryType = 'arraybuffer'
        constructor(url: string) {
            wsUrls.push(url)
        }
        send() {}
        close() {}
    })
    vi.stubGlobal('ResizeObserver', class {
        observe() {}
        disconnect() {}
    })
    vi.stubGlobal('requestAnimationFrame', (cb: FrameRequestCallback) => {
        cb(0)
        return 0
    })
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve({ ok: true, json: () => Promise.resolve([]) })))
})

afterEach(() => {
    useAppLayoutStore().disposeEmSession()
    wrapper?.unmount()
    wrapper = undefined
    vi.unstubAllGlobals()
})

describe('EngineeringManager page and settings modal', () => {
    it('renders the global Engineering Manager header, directory, and terminal slot', async () => {
        const w = await mountPage()

        expect(w.get('[data-testid="engineering-manager-page"]').text()).toContain('Engineering Manager')
        expect(w.get('[data-testid="engineering-manager-page"]').text()).toContain('GLOBAL')
        expect(w.get('[data-testid="em-model-summary"]').text()).toContain('claude · claude-sonnet-5')
        expect(w.get('[data-testid="em-working-directory"]').text()).toContain('~/keera-em')
        expect(w.find('[data-testid="engineering-manager-terminal"]').exists()).toBe(true)
    })

    it('opens the configuration modal and persists directory, provider, model, and instructions', async () => {
        const w = await mountPage()

        await w.get('[data-testid="em-configure-button"]').trigger('click')
        await flushPromises()

        const form = document.querySelector('[data-testid="engineering-manager-settings-form"]')!
        expect(form).not.toBeNull()

        const dirInput = form.querySelector<HTMLInputElement>('input[name="working_directory"]')!
        dirInput.value = '/tmp/my-em-notes'
        dirInput.dispatchEvent(new Event('input'))

        const providerSelect = form.querySelector<HTMLSelectElement>('select[name="provider"]')!
        providerSelect.value = 'codex'
        providerSelect.dispatchEvent(new Event('change'))
        await flushPromises()

        const promptInput = form.querySelector<HTMLTextAreaElement>('textarea[name="system_prompt"]')!
        promptInput.value = 'Maintain daily progress logs.'
        promptInput.dispatchEvent(new Event('input'))

        form.dispatchEvent(new Event('submit'))
        await flushPromises()

        expect(patchMock).toHaveBeenCalledWith(
            '/api/engineering-manager',
            expect.objectContaining({
                working_directory: '/tmp/my-em-notes',
                provider: 'codex',
                model: 'gpt-5.6-luna',
                system_prompt: 'Maintain daily progress logs.',
            }),
        )
        expect(useAppLayoutStore().showEngineeringManagerSettings).toBe(false)
    })

    it('calls the restart endpoint when clicking Restart', async () => {
        const w = await mountPage()

        await w.get('[data-testid="em-restart-button"]').trigger('click')
        await flushPromises()

        expect(postMock).toHaveBeenCalledWith('/api/engineering-manager/restart')
    })

    it('opens a new WebSocket and re-attaches the terminal when settings change', async () => {
        const w = await mountPage()
        const slot = w.get('[data-testid="engineering-manager-terminal"]').element
        expect(slot.children.length).toBe(1)
        expect(wsUrls).toHaveLength(1)

        await w.get('[data-testid="em-configure-button"]').trigger('click')
        await flushPromises()

        const form = document.querySelector('[data-testid="engineering-manager-settings-form"]')!
        const thinkingSelect = form.querySelector<HTMLSelectElement>('select[name="thinking_level"]')!
        thinkingSelect.value = 'high'
        thinkingSelect.dispatchEvent(new Event('change'))
        form.dispatchEvent(new Event('submit'))
        await flushPromises()

        expect(wsUrls).toHaveLength(2)
        expect(wsUrls[1]).toContain('/engineering-manager/ws')
        expect(slot.children.length).toBe(1)
    })
})
