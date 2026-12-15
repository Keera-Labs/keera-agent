// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'
import { useAppearanceSettingsStore } from '@/stores/appearanceSettingsStore'
import { useEditorSettingsStore } from '@/stores/editorSettingsStore'
import EditorSection from './EditorSection.vue'

describe('EditorSection', () => {
    beforeEach(() => {
        setActivePinia(createPinia())
        localStorage.clear()
        document.documentElement.style.removeProperty('--ui-scale')
    })

    function mountSection() {
        const pinia = createPinia()
        setActivePinia(pinia)
        return {
            w: mount(EditorSection, { global: { plugins: [pinia] } }),
            editor: useEditorSettingsStore(pinia),
            appearance: useAppearanceSettingsStore(pinia),
        }
    }

    it('renders all editor and appearance sections', () => {
        const { w } = mountSection()

        expect(w.text()).toContain('OPEN IN')
        expect(w.text()).toContain('DIFFS')
        expect(w.text()).toContain('TEXT')
        expect(w.text()).toContain('THEME')
        expect(w.text()).toContain('EDITING')
        expect(w.text()).toContain('SEND TO AGENT')
        expect(w.text()).toContain('FILES')
    })

    it('updates draft fields for Open In, Diffs, Text, Theme, Editing, and Send to Agent', async () => {
        const { w, editor } = mountSection()

        await w.get('[data-open-with="cursor"]').trigger('click')
        await w.get('[data-testid="toggle-open-worktree"]').trigger('click')
        await w.get('[data-diff-view="inline"]').trigger('click')
        await w.get('[data-diff-compare="latest"]').trigger('click')
        await w.get('[data-diff-context="10"]').trigger('click')
        await w.get('[data-testid="toggle-diff-hide-whitespace"]').trigger('click')
        await w.get('[data-word-wrap="on"]').trigger('click')
        await w.get('[data-tab-size="2"]').trigger('click')
        await w.get('[data-show-chip="show_minimap"]').trigger('click')
        await w.get('[data-show-chip="show_line_numbers"]').trigger('click')
        await w.get('[data-theme-option="dark"]').trigger('click')
        await w.get('[data-testid="syntax-theme"]').setValue('vs-dark')
        await w.get('[data-testid="toggle-format-on-save"]').trigger('click')
        await w.get('[data-auto-save="switch"]').trigger('click')
        await w.get('[data-testid="send-shortcut"]').setValue('⌘⇧L')
        await w.get('[data-send-target="ask"]').trigger('click')
        await w.get('[data-testid="toggle-send-include-path"]').trigger('click')

        expect(editor.dirty).toBe(true)
        expect(editor.draft).toMatchObject({
            open_with: 'cursor',
            open_worktree: false,
            diff_view: 'inline',
            diff_compare: 'latest',
            diff_context: '10',
            diff_hide_whitespace: true,
            word_wrap: 'on',
            tab_size: '2',
            show_minimap: true,
            show_line_numbers: false,
            theme: 'dark',
            syntax_theme: 'vs-dark',
            format_on_save: false,
            auto_save: 'switch',
            send_to_agent_shortcut: '⌘⇧L',
            send_to_agent_target: 'ask',
            send_include_path: false,
        })
    })

    it('updates appearance UI font size draft and resets to default', async () => {
        const { w, appearance } = mountSection()

        await w.get('[data-ui-preset="15"]').trigger('click')
        expect(appearance.draft).toBe(15)
        expect(appearance.dirty).toBe(true)

        await w.get('[data-testid="ui-font-size-reset"]').trigger('click')
        expect(appearance.draft).toBe(13)
        expect(appearance.isDefault).toBe(true)
    })
})
