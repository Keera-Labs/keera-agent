import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { applyTerminalFont } from '@/composables/useTerminalSessions'
import { clampFontSize, fontStack, type FontFamilyId } from '@/editor/fonts'
import type { SettingsFormSaveState } from '@/stores/settingsFormStore'

export type OpenWith = 'keera' | 'vscode' | 'cursor' | 'zed' | 'jetbrains'
export type DiffView = 'side' | 'inline'
export type DiffCompare = 'base' | 'latest'
export type DiffContext = '3' | '10' | 'all'
export type WordWrap = 'off' | 'on' | 'diffs'
export type TabSize = '2' | '4' | 'detect'
export type ThemePreference = 'light' | 'dark' | 'system'
export type SyntaxTheme = 'keera-light' | 'github-light' | 'vs' | 'vs-dark'
export type AutoSaveMode = 'off' | 'delay' | 'switch'
export type SendToAgentTarget = 'worktree' | 'ask'

export interface FileTreeFilters {
    hide_hidden: boolean
    hide_ignored: boolean
    hidden_patterns: string[]
}

export interface EditorSettings extends FileTreeFilters {
    font_family: FontFamilyId
    font_size: number
    open_with: OpenWith
    open_worktree: boolean
    diff_view: DiffView
    diff_compare: DiffCompare
    diff_context: DiffContext
    diff_hide_whitespace: boolean
    word_wrap: WordWrap
    tab_size: TabSize
    show_line_numbers: boolean
    show_indent_guides: boolean
    show_whitespace: boolean
    show_minimap: boolean
    theme: ThemePreference
    syntax_theme: SyntaxTheme
    format_on_save: boolean
    auto_save: AutoSaveMode
    send_to_agent_shortcut: string
    send_to_agent_target: SendToAgentTarget
    send_include_path: boolean
}

interface EditorSettingsAttributes extends Partial<EditorSettings> {
    font_family: FontFamilyId
    font_size: number
    customized: boolean
}

export const EDITOR_SETTINGS_URL = '/api/settings/editor'

export const DEFAULT_EDITOR_SETTINGS: EditorSettings = {
    font_family: 'dank-mono',
    font_size: 13,
    hide_hidden: false,
    hide_ignored: false,
    hidden_patterns: [],
    open_with: 'keera',
    open_worktree: true,
    diff_view: 'side',
    diff_compare: 'base',
    diff_context: '3',
    diff_hide_whitespace: false,
    word_wrap: 'diffs',
    tab_size: 'detect',
    show_line_numbers: true,
    show_indent_guides: true,
    show_whitespace: false,
    show_minimap: false,
    theme: 'system',
    syntax_theme: 'keera-light',
    format_on_save: true,
    auto_save: 'delay',
    send_to_agent_shortcut: '⌘L',
    send_to_agent_target: 'worktree',
    send_include_path: true,
}

const copy = (s: EditorSettings): EditorSettings => ({ ...s, hidden_patterns: [...s.hidden_patterns] })

const cleanPatterns = (patterns: string[]) => patterns.map(p => p.trim()).filter(Boolean)

export function monacoThemeFor(syntaxTheme: SyntaxTheme): 'github-light' | 'vs' | 'vs-dark' {
    if (syntaxTheme === 'vs' || syntaxTheme === 'vs-dark') return syntaxTheme
    return 'github-light'
}

export type SaveState = SettingsFormSaveState

async function request(init?: RequestInit): Promise<EditorSettingsAttributes> {
    const res = await fetch(EDITOR_SETTINGS_URL, init)
    if (!res.ok) throw new Error(`Failed to ${init?.method === 'PATCH' ? 'save' : 'load'} editor settings`)
    return (await res.json()).data.attributes
}

export const useEditorSettingsStore = defineStore('editorSettings', () => {
    const saved = ref<EditorSettings>(copy(DEFAULT_EDITOR_SETTINGS))
    const draft = ref<EditorSettings>(copy(DEFAULT_EDITOR_SETTINGS))
    const customized = ref(false)
    const saveState = ref<SaveState>('idle')
    const error = ref('')

    const dirty = computed(() => JSON.stringify(draft.value) !== JSON.stringify(saved.value))

    const font = computed(() => ({
        fontFamily: fontStack(saved.value.font_family),
        fontSize: saved.value.font_size,
    }))

    const monacoTheme = computed(() => monacoThemeFor(saved.value.syntax_theme))

    const editorOptions = computed(() => ({
        ...font.value,
        wordWrap: (saved.value.word_wrap === 'on' ? 'on' : 'off') as 'on' | 'off',
        lineNumbers: (saved.value.show_line_numbers ? 'on' : 'off') as 'on' | 'off',
        guides: { indentation: saved.value.show_indent_guides },
        renderWhitespace: (saved.value.show_whitespace ? 'all' : 'none') as 'all' | 'none',
        minimap: { enabled: saved.value.show_minimap },
        detectIndentation: saved.value.tab_size === 'detect',
        tabSize: saved.value.tab_size === '2' ? 2 : 4,
    }))

    const diffOptions = computed(() => ({
        ...font.value,
        wordWrap: (saved.value.word_wrap === 'off' ? 'off' : 'on') as 'on' | 'off',
        lineNumbers: (saved.value.show_line_numbers ? 'on' : 'off') as 'on' | 'off',
        guides: { indentation: saved.value.show_indent_guides },
        renderWhitespace: (saved.value.show_whitespace ? 'all' : 'none') as 'all' | 'none',
        minimap: { enabled: saved.value.show_minimap },
        ignoreTrimWhitespace: saved.value.diff_hide_whitespace,
        hideUnchangedRegions: saved.value.diff_context === 'all'
            ? { enabled: false }
            : { enabled: true, contextLineCount: Number(saved.value.diff_context) },
    }))

    const fileFilters = computed<FileTreeFilters>(() => ({
        hide_hidden: saved.value.hide_hidden,
        hide_ignored: saved.value.hide_ignored,
        hidden_patterns: saved.value.hidden_patterns,
    }))

    function accept(attrs: EditorSettingsAttributes) {
        const { customized: isCustomized, ...rest } = attrs
        saved.value = {
            ...DEFAULT_EDITOR_SETTINGS,
            ...rest,
            hidden_patterns: [...(rest.hidden_patterns ?? [])],
        }
        draft.value = copy(saved.value)
        customized.value = isCustomized
    }

    async function load() {
        try {
            accept(await request())
        } catch {
            return
        }
    }

    async function persist(values: EditorSettings) {
        saveState.value = 'saving'
        error.value = ''
        try {
            accept(await request({
                method: 'PATCH',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    ...values,
                    font_size: clampFontSize(values.font_size),
                    hidden_patterns: cleanPatterns(values.hidden_patterns),
                }),
            }))
            saveState.value = 'saved'
        } catch (e) {
            error.value = e instanceof Error ? e.message : String(e)
            saveState.value = 'error'
        }
    }

    const save = () => persist(draft.value)

    const setFileFilters = (filters: Partial<FileTreeFilters>) => persist({ ...saved.value, ...filters })

    function discard() {
        draft.value = copy(saved.value)
        saveState.value = 'idle'
        error.value = ''
    }

    watch([font, customized], ([next, custom]) => { if (custom) applyTerminalFont(next) })

    return {
        saved,
        draft,
        customized,
        saveState,
        error,
        dirty,
        font,
        monacoTheme,
        editorOptions,
        diffOptions,
        fileFilters,
        load,
        save,
        setFileFilters,
        discard,
    }
})
