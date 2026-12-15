// @vitest-environment jsdom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia, type Pinia } from 'pinia'
import { defineComponent, nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { DEFAULT_EDITOR_SETTINGS, useEditorSettingsStore } from '@/stores/editorSettingsStore'
import { useResolvedTheme } from './useResolvedTheme'

function mountHarness(pinia: Pinia) {
    const Harness = defineComponent({
        setup() {
            return useResolvedTheme()
        },
        template: '<div :data-theme="resolvedTheme" :data-dark="String(isDark)" />',
    })
    return mount(Harness, { global: { plugins: [pinia] } })
}

describe('useResolvedTheme', () => {
    let pinia: Pinia
    let mediaMatches = false
    let mediaListeners: Array<(event: MediaQueryListEvent) => void> = []

    beforeEach(() => {
        pinia = createPinia()
        setActivePinia(pinia)
        mediaMatches = false
        mediaListeners = []
        document.documentElement.classList.remove('dark')
        vi.stubGlobal('matchMedia', vi.fn(() => ({
            get matches() { return mediaMatches },
            addEventListener: (_: string, listener: (event: MediaQueryListEvent) => void) => {
                mediaListeners.push(listener)
            },
            removeEventListener: (_: string, listener: (event: MediaQueryListEvent) => void) => {
                mediaListeners = mediaListeners.filter(item => item !== listener)
            },
        })))
    })

    afterEach(() => {
        vi.unstubAllGlobals()
        document.documentElement.classList.remove('dark')
    })

    it('follows editorSettingsStore saved theme preference', async () => {
        const settings = useEditorSettingsStore()
        settings.saved = { ...DEFAULT_EDITOR_SETTINGS, theme: 'light' }
        const wrapper = mountHarness(pinia)

        expect(wrapper.attributes('data-theme')).toBe('light')

        settings.saved = { ...DEFAULT_EDITOR_SETTINGS, theme: 'dark' }
        await nextTick()
        expect(wrapper.attributes('data-theme')).toBe('dark')
        expect(wrapper.attributes('data-dark')).toBe('true')

        settings.saved = { ...DEFAULT_EDITOR_SETTINGS, theme: 'light' }
        await nextTick()
        expect(wrapper.attributes('data-theme')).toBe('light')
    })

    it('tracks system prefers-color-scheme when preference is system', async () => {
        const settings = useEditorSettingsStore()
        settings.saved = { ...DEFAULT_EDITOR_SETTINGS, theme: 'system' }
        const wrapper = mountHarness(pinia)

        expect(wrapper.attributes('data-theme')).toBe('light')

        mediaMatches = true
        mediaListeners.forEach(listener => listener({ matches: true } as MediaQueryListEvent))
        await nextTick()
        expect(wrapper.attributes('data-theme')).toBe('dark')
    })

    it('tracks html dark class when preference is system', async () => {
        const settings = useEditorSettingsStore()
        settings.saved = { ...DEFAULT_EDITOR_SETTINGS, theme: 'system' }
        document.documentElement.classList.add('dark')
        const wrapper = mountHarness(pinia)
        await nextTick()

        expect(wrapper.attributes('data-theme')).toBe('dark')
    })
})
