// @vitest-environment happy-dom
import { PiniaColada } from '@pinia/colada'
import { mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { reactive } from 'vue'
import { useAppLayoutStore } from '@/stores/appLayoutStore'
import Settings from './Index.vue'

vi.mock('@inertiajs/vue3', () => ({
    Head: { render: () => null },
    usePage: () => reactive({ component: 'settings/Index', url: '/settings', props: {} }),
    router: { visit: vi.fn() },
}))

function mountAt(url: string) {
    window.history.replaceState({}, '', url)
    const pinia = createPinia()
    mount(Settings, { global: { plugins: [pinia, PiniaColada] } })
    return useAppLayoutStore(pinia)
}

beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve({ ok: false, json: () => Promise.resolve({}) })))
})

afterEach(() => vi.unstubAllGlobals())

describe('Settings entry page', () => {
    it('opens the Settings modal on the default global section', () => {
        const layout = mountAt('/settings')
        expect(layout.settingsSection).toBe('models')
        expect(layout.settingsProjectSlug).toBeNull()
    })

    it('opens the section named in ?section=', () => {
        const layout = mountAt('/settings?section=editor')
        expect(layout.settingsSection).toBe('editor')
        expect(layout.settingsProjectSlug).toBeNull()
    })

    it('opens project scope when ?project= is provided', () => {
        const layout = mountAt('/settings?project=salut-ai&section=commands')
        expect(layout.settingsSection).toBe('commands')
        expect(layout.settingsProjectSlug).toBe('salut-ai')
    })
})
