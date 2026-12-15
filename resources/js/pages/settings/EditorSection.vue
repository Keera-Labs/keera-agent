<script setup lang="ts">
import { storeToRefs } from 'pinia'
import { computed } from 'vue'
import Icon from '@/components/ui/Icon.vue'
import TagInput from '@/components/ui/TagInput.vue'
import {
    clampFontSize,
    FONT_OPTIONS,
    FONT_SIZE_PRESETS,
    fontLabel,
    fontStack,
    isFontAvailable,
    MAX_FONT_SIZE,
    MIN_FONT_SIZE,
    type FontFamilyId,
} from '@/editor/fonts'
import { useAppearanceSettingsStore } from '@/stores/appearanceSettingsStore'
import {
    useEditorSettingsStore,
    type AutoSaveMode,
    type DiffCompare,
    type DiffContext,
    type DiffView,
    type OpenWith,
    type SendToAgentTarget,
    type SyntaxTheme,
    type TabSize,
    type ThemePreference,
    type WordWrap,
} from '@/stores/editorSettingsStore'
import { color } from '@/tokens'
import { DEFAULT_UI_FONT_SIZE, MAX_UI_FONT_SIZE, MIN_UI_FONT_SIZE } from '@/utils/uiFontSize'

const { draft } = storeToRefs(useEditorSettingsStore())
const appearance = useAppearanceSettingsStore()
const { draft: uiDraft, isDefault: isUiDefault } = storeToRefs(appearance)

const fontOptions = FONT_OPTIONS.map(option => ({ ...option, available: isFontAvailable(option) }))

const previewStyle = computed(() => ({
    fontFamily: fontStack(draft.value.font_family),
    fontSize: `${draft.value.font_size}px`,
}))

const openWithOptions: { value: OpenWith; label: string }[] = [
    { value: 'keera', label: 'Keera' },
    { value: 'vscode', label: 'VS Code' },
    { value: 'cursor', label: 'Cursor' },
    { value: 'zed', label: 'Zed' },
    { value: 'jetbrains', label: 'JetBrains' },
]

const diffViewOptions: { value: DiffView; label: string }[] = [
    { value: 'side', label: 'Side by side' },
    { value: 'inline', label: 'Inline' },
]

const diffCompareOptions: { value: DiffCompare; label: string }[] = [
    { value: 'base', label: 'Merge base' },
    { value: 'latest', label: 'Latest base branch' },
]

const diffContextOptions: { value: DiffContext; label: string }[] = [
    { value: '3', label: '3' },
    { value: '10', label: '10' },
    { value: 'all', label: 'All' },
]

const wordWrapOptions: { value: WordWrap; label: string }[] = [
    { value: 'off', label: 'Off' },
    { value: 'on', label: 'On' },
    { value: 'diffs', label: 'In diffs' },
]

const tabSizeOptions: { value: TabSize; label: string }[] = [
    { value: '2', label: '2' },
    { value: '4', label: '4' },
    { value: 'detect', label: 'From file' },
]

const showChips = [
    { key: 'show_line_numbers', label: 'Line numbers' },
    { key: 'show_indent_guides', label: 'Indent guides' },
    { key: 'show_whitespace', label: 'Whitespace' },
    { key: 'show_minimap', label: 'Minimap' },
] as const

const themeOptions: { value: ThemePreference; label: string }[] = [
    { value: 'light', label: 'Light' },
    { value: 'dark', label: 'Dark' },
    { value: 'system', label: 'System' },
]

const syntaxThemeOptions: { value: SyntaxTheme; label: string }[] = [
    { value: 'keera-light', label: 'Keera Light' },
    { value: 'github-light', label: 'GitHub Light' },
    { value: 'vs', label: 'VS Light' },
    { value: 'vs-dark', label: 'VS Dark' },
]

const uiSizePresets = [
    { size: 11, label: 'Compact' },
    { size: DEFAULT_UI_FONT_SIZE, label: 'Default' },
    { size: 15, label: 'Comfort' },
    { size: MAX_UI_FONT_SIZE, label: 'Large' },
]

const autoSaveOptions: { value: AutoSaveMode; label: string }[] = [
    { value: 'off', label: 'Off' },
    { value: 'delay', label: 'After 1s' },
    { value: 'switch', label: 'On tab switch' },
]

const shortcutOptions = ['⌘L', '⌘⇧L', '⌘K', '⌃L']

const sendTargetOptions: { value: SendToAgentTarget; label: string }[] = [
    { value: 'worktree', label: 'Worktree’s agent' },
    { value: 'ask', label: 'Ask each time' },
]

const fileToggles = [
    { key: 'hide_hidden', label: 'Hide hidden files', desc: 'Dotfiles and dot-folders such as .env and .github.' },
    { key: 'hide_ignored', label: 'Hide git-ignored files', desc: 'Anything .gitignore excludes. Tracked files always stay visible.' },
] as const

function setFamily(id: string) {
    draft.value.font_family = id as FontFamilyId
}

function setSize(size: number) {
    draft.value.font_size = clampFontSize(size)
}

function setSyntaxTheme(theme: string) {
    draft.value.syntax_theme = theme as SyntaxTheme
}

function setShortcut(shortcut: string) {
    draft.value.send_to_agent_shortcut = shortcut
}

const sectionHeading = 'm-0 mb-1 text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]'
const rowClass = 'flex items-center gap-5 py-3.5 border-b border-[#F0EEEA]'
const rowLabel = 'text-[13.5px] font-semibold text-[#1F1F1E]'
const rowDesc = 'text-[12.5px] text-[#6B6A66]'
const segGroup = 'flex-none flex gap-0.5 p-[3px] rounded-[9px] bg-[#F2F1EE]'
const segBtn = (active: boolean) => [
    'h-[30px] px-3 inline-flex items-center gap-1.5 border-0 rounded-[7px] text-[12.5px] cursor-pointer transition-colors',
    active
        ? 'bg-white text-[#1F1F1E] font-semibold shadow-[0_1px_2px_rgba(20,20,19,0.12)]'
        : 'bg-transparent text-[#5F5E5A] hover:text-[#1F1F1E]',
]
const switchTrack = (on: boolean) => [
    'flex-none w-[38px] h-[22px] p-0 border-0 rounded-full relative cursor-pointer transition-colors',
    on ? 'bg-[#1F1F1E]' : 'bg-[#D6D4CE]',
]
const switchKnob = (on: boolean) => [
    'absolute top-[3px] w-4 h-4 rounded-full bg-white shadow-[0_1px_2px_rgba(0,0,0,0.2)] transition-[left] duration-150',
    on ? 'left-[19px]' : 'left-[3px]',
]
const chipBtn = (on: boolean) => [
    'h-[30px] px-2.5 rounded-[7px] text-[12.5px] border cursor-pointer transition-colors',
    on
        ? 'border-[#1F1F1E] bg-[#1F1F1E] text-white'
        : 'border-[#DEDCD6] bg-white text-[#3D3C39] hover:bg-[#FAFAF8]',
]
const selectClass = 'flex-none min-w-[150px] h-[34px] px-2.5 border border-[#E2E0DA] rounded-[8px] bg-white text-[12.5px] text-[#1F1F1E] outline-none cursor-pointer focus:border-[#1F1F1E]'
const stepButton = 'w-7 h-7 flex items-center justify-center text-[#5F5E5A] hover:bg-black/[0.04] cursor-pointer disabled:opacity-40 disabled:cursor-default'
</script>

<template>
    <div
        class="flex-1 min-w-0 min-h-0 overflow-y-auto px-9 pt-[26px] pb-[30px]"
        data-testid="editor-section"
    >
        <div class="max-w-[760px] flex flex-col gap-[30px]">
            <div class="flex flex-col gap-1">
                <h2 class="m-0 text-[20px] font-bold tracking-[-0.01em] text-[#1F1F1E]">Editor</h2>
                <p class="m-0 text-[13px] text-[#6B6A66]">
                    How code, diffs and selections look and where files open.
                </p>
            </div>

            <section class="flex flex-col" aria-labelledby="editor-open-in">
                <h3 id="editor-open-in" :class="sectionHeading">OPEN IN</h3>

                <div :class="rowClass">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span :class="rowLabel">Open files with</span>
                        <span :class="rowDesc">Where a file opens when you click it.</span>
                    </span>
                    <div role="radiogroup" aria-label="Open files with" :class="segGroup">
                        <button
                            v-for="option in openWithOptions"
                            :key="option.value"
                            type="button"
                            role="radio"
                            :data-open-with="option.value"
                            :aria-checked="draft.open_with === option.value"
                            :class="segBtn(draft.open_with === option.value)"
                            @click="draft.open_with = option.value"
                        >
                            {{ option.label }}
                        </button>
                    </div>
                </div>

                <div :class="rowClass">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span :class="rowLabel">Open the agent’s worktree</span>
                        <span :class="rowDesc">Open the agent’s copy of the repo, not your main checkout.</span>
                    </span>
                    <button
                        type="button"
                        role="switch"
                        data-testid="toggle-open-worktree"
                        aria-label="Open the agent’s worktree"
                        :aria-checked="draft.open_worktree"
                        :class="switchTrack(draft.open_worktree)"
                        @click="draft.open_worktree = !draft.open_worktree"
                    >
                        <span :class="switchKnob(draft.open_worktree)" />
                    </button>
                </div>
            </section>

            <section class="flex flex-col" aria-labelledby="editor-diffs">
                <h3 id="editor-diffs" :class="sectionHeading">DIFFS</h3>

                <div :class="rowClass">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span :class="rowLabel">Default diff view</span>
                        <span :class="rowDesc">How changes show in the diff window.</span>
                    </span>
                    <div role="radiogroup" aria-label="Default diff view" :class="segGroup">
                        <button
                            v-for="option in diffViewOptions"
                            :key="option.value"
                            type="button"
                            role="radio"
                            :data-diff-view="option.value"
                            :aria-checked="draft.diff_view === option.value"
                            :class="segBtn(draft.diff_view === option.value)"
                            @click="draft.diff_view = option.value"
                        >
                            {{ option.label }}
                        </button>
                    </div>
                </div>

                <div :class="rowClass">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span :class="rowLabel">Compare against</span>
                        <span :class="rowDesc">What “changes” means for a branch.</span>
                    </span>
                    <div role="radiogroup" aria-label="Compare against" :class="segGroup">
                        <button
                            v-for="option in diffCompareOptions"
                            :key="option.value"
                            type="button"
                            role="radio"
                            :data-diff-compare="option.value"
                            :aria-checked="draft.diff_compare === option.value"
                            :class="segBtn(draft.diff_compare === option.value)"
                            @click="draft.diff_compare = option.value"
                        >
                            {{ option.label }}
                        </button>
                    </div>
                </div>

                <div :class="rowClass">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span :class="rowLabel">Unchanged lines around changes</span>
                        <span :class="rowDesc">The rest collapse and can be expanded.</span>
                    </span>
                    <div role="radiogroup" aria-label="Unchanged lines around changes" :class="segGroup">
                        <button
                            v-for="option in diffContextOptions"
                            :key="option.value"
                            type="button"
                            role="radio"
                            :data-diff-context="option.value"
                            :aria-checked="draft.diff_context === option.value"
                            :class="segBtn(draft.diff_context === option.value)"
                            @click="draft.diff_context = option.value"
                        >
                            {{ option.label }}
                        </button>
                    </div>
                </div>

                <div :class="rowClass">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span :class="rowLabel">Hide whitespace-only changes</span>
                        <span :class="rowDesc">Ignore lines where only spaces or tabs changed.</span>
                    </span>
                    <button
                        type="button"
                        role="switch"
                        data-testid="toggle-diff-hide-whitespace"
                        aria-label="Hide whitespace-only changes"
                        :aria-checked="draft.diff_hide_whitespace"
                        :class="switchTrack(draft.diff_hide_whitespace)"
                        @click="draft.diff_hide_whitespace = !draft.diff_hide_whitespace"
                    >
                        <span :class="switchKnob(draft.diff_hide_whitespace)" />
                    </button>
                </div>
            </section>

            <section class="flex flex-col" aria-labelledby="editor-text">
                <h3 id="editor-text" :class="sectionHeading">TEXT</h3>

                <div class="flex flex-col gap-3 py-3.5 border-b border-[#F0EEEA]">
                    <div class="flex items-center gap-5">
                        <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                            <span class="inline-flex items-center gap-2">
                                <span :class="rowLabel">Font</span>
                                <span
                                    data-testid="font-size-badge"
                                    class="rounded px-1.5 py-px text-[11px] font-mono font-medium bg-[#F2F1EE] text-[#5F5E5A]"
                                >
                                    {{ draft.font_size }}px
                                </span>
                            </span>
                            <span :class="rowDesc">Also used by the terminal unless set there.</span>
                        </span>
                        <div class="flex-none flex items-center gap-2">
                            <select
                                data-testid="font-family"
                                aria-label="Font family"
                                :class="[selectClass, 'font-mono min-w-[170px]']"
                                :style="{ fontFamily: fontStack(draft.font_family) }"
                                :value="draft.font_family"
                                @change="setFamily(($event.target as HTMLSelectElement).value)"
                            >
                                <option
                                    v-for="option in fontOptions"
                                    :key="option.id"
                                    :value="option.id"
                                    :disabled="!option.available && option.id !== draft.font_family"
                                >
                                    {{ option.label }}{{ option.available ? '' : ' (not installed)' }}
                                </option>
                            </select>
                            <div class="flex items-center border border-[#E2E0DA] rounded-[8px] overflow-hidden bg-white h-[34px]">
                                <button
                                    type="button"
                                    aria-label="Decrease font size"
                                    :class="stepButton"
                                    :disabled="draft.font_size <= MIN_FONT_SIZE"
                                    @click="setSize(draft.font_size - 1)"
                                >−</button>
                                <input
                                    data-testid="font-size-input"
                                    type="number"
                                    aria-label="Font size in pixels"
                                    :min="MIN_FONT_SIZE"
                                    :max="MAX_FONT_SIZE"
                                    class="w-11 h-7 border-x border-[#E2E0DA] text-center text-[12.5px] font-mono text-[#1F1F1E] outline-none [appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none"
                                    :value="draft.font_size"
                                    @change="setSize(Number(($event.target as HTMLInputElement).value))"
                                >
                                <button
                                    type="button"
                                    aria-label="Increase font size"
                                    :class="stepButton"
                                    :disabled="draft.font_size >= MAX_FONT_SIZE"
                                    @click="setSize(draft.font_size + 1)"
                                >+</button>
                            </div>
                        </div>
                    </div>

                    <div class="flex flex-wrap items-center gap-1.5" role="group" aria-label="Font size presets">
                        <button
                            v-for="preset in FONT_SIZE_PRESETS"
                            :key="preset.size"
                            type="button"
                            :data-preset="preset.size"
                            :aria-pressed="draft.font_size === preset.size"
                            :class="chipBtn(draft.font_size === preset.size)"
                            @click="setSize(preset.size)"
                        >
                            {{ preset.size }}px · {{ preset.label }}
                        </button>
                    </div>

                    <pre
                        data-testid="font-preview"
                        class="m-0 rounded-[8px] border border-[#E2E0DA] bg-[#FAFAF8] px-3.5 py-2.5 overflow-x-auto leading-[1.6] text-[#1F1F1E]"
                        :style="previewStyle"
                    ><span class="text-[#8C959F] italic">// {{ fontLabel(draft.font_family) }} · {{ draft.font_size }}px</span>
<span class="text-[#cf222e]">const</span> <span class="text-[#8250df]">calculateVat</span> = (<span class="text-[#953800]">cart</span>: <span class="text-[#0550ae]">CartState</span>): <span class="text-[#0550ae]">number</span> =&gt; {
  <span class="text-[#cf222e]">return</span> Math.<span class="text-[#8250df]">round</span>(cart.subtotal * <span class="text-[#0550ae]">0.20</span> * <span class="text-[#0550ae]">100</span>) / <span class="text-[#0550ae]">100</span>;
};</pre>
                </div>

                <div :class="rowClass">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span :class="rowLabel">Word wrap</span>
                        <span :class="rowDesc">Wrap long lines instead of scrolling sideways.</span>
                    </span>
                    <div role="radiogroup" aria-label="Word wrap" :class="segGroup">
                        <button
                            v-for="option in wordWrapOptions"
                            :key="option.value"
                            type="button"
                            role="radio"
                            :data-word-wrap="option.value"
                            :aria-checked="draft.word_wrap === option.value"
                            :class="segBtn(draft.word_wrap === option.value)"
                            @click="draft.word_wrap = option.value"
                        >
                            {{ option.label }}
                        </button>
                    </div>
                </div>

                <div :class="rowClass">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span :class="rowLabel">Tab size</span>
                        <span :class="rowDesc">Spaces per indent level.</span>
                    </span>
                    <div role="radiogroup" aria-label="Tab size" :class="segGroup">
                        <button
                            v-for="option in tabSizeOptions"
                            :key="option.value"
                            type="button"
                            role="radio"
                            :data-tab-size="option.value"
                            :aria-checked="draft.tab_size === option.value"
                            :class="segBtn(draft.tab_size === option.value)"
                            @click="draft.tab_size = option.value"
                        >
                            {{ option.label }}
                        </button>
                    </div>
                </div>

                <div :class="rowClass">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span :class="rowLabel">Show</span>
                        <span :class="rowDesc">Extra guides in the code view.</span>
                    </span>
                    <div class="flex-none flex flex-wrap gap-1.5">
                        <button
                            v-for="chip in showChips"
                            :key="chip.key"
                            type="button"
                            :data-show-chip="chip.key"
                            :aria-pressed="draft[chip.key]"
                            :class="chipBtn(draft[chip.key])"
                            @click="draft[chip.key] = !draft[chip.key]"
                        >
                            {{ chip.label }}
                        </button>
                    </div>
                </div>
            </section>

            <section class="flex flex-col" aria-labelledby="editor-theme">
                <h3 id="editor-theme" :class="sectionHeading">THEME</h3>

                <div :class="rowClass">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span :class="rowLabel">Appearance</span>
                        <span :class="rowDesc">Light, dark, or follow your system.</span>
                    </span>
                    <div role="radiogroup" aria-label="Appearance" :class="segGroup">
                        <button
                            v-for="option in themeOptions"
                            :key="option.value"
                            type="button"
                            role="radio"
                            :data-theme-option="option.value"
                            :aria-checked="draft.theme === option.value"
                            :class="segBtn(draft.theme === option.value)"
                            @click="draft.theme = option.value"
                        >
                            {{ option.label }}
                        </button>
                    </div>
                </div>

                <div :class="rowClass">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span :class="rowLabel">Syntax colors</span>
                        <span :class="rowDesc">Colors used for code.</span>
                    </span>
                    <select
                        data-testid="syntax-theme"
                        aria-label="Syntax colors"
                        :class="selectClass"
                        :value="draft.syntax_theme"
                        @change="setSyntaxTheme(($event.target as HTMLSelectElement).value)"
                    >
                        <option v-for="option in syntaxThemeOptions" :key="option.value" :value="option.value">
                            {{ option.label }}
                        </option>
                    </select>
                </div>

                <div class="flex flex-col gap-3 py-3.5 border-b border-[#F0EEEA]" data-testid="appearance-section">
                    <div class="flex items-center gap-5">
                        <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                            <span class="inline-flex items-center gap-2">
                                <span :class="rowLabel">UI font size</span>
                                <span
                                    data-testid="ui-font-size-badge"
                                    class="rounded px-1.5 py-px text-[11px] font-mono font-medium bg-[#F2F1EE] text-[#5F5E5A]"
                                >
                                    {{ uiDraft }}px
                                </span>
                            </span>
                            <span :class="rowDesc">
                                Text size for the sidebar, toolbars, panels, pages and dialogs.
                            </span>
                        </span>
                        <div class="flex items-center border border-[#E2E0DA] rounded-[8px] overflow-hidden shrink-0 bg-white h-[34px]">
                            <button
                                type="button"
                                aria-label="Decrease UI font size"
                                :class="stepButton"
                                :disabled="uiDraft <= MIN_UI_FONT_SIZE"
                                @click="appearance.setSize(uiDraft - 1)"
                            >−</button>
                            <input
                                data-testid="ui-font-size-input"
                                type="number"
                                aria-label="UI font size in pixels"
                                :min="MIN_UI_FONT_SIZE"
                                :max="MAX_UI_FONT_SIZE"
                                class="w-11 h-7 border-x border-[#E2E0DA] text-center text-[12.5px] font-mono text-[#1F1F1E] outline-none [appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none"
                                :value="uiDraft"
                                @change="appearance.setSize(Number(($event.target as HTMLInputElement).value))"
                            >
                            <button
                                type="button"
                                aria-label="Increase UI font size"
                                :class="stepButton"
                                :disabled="uiDraft >= MAX_UI_FONT_SIZE"
                                @click="appearance.setSize(uiDraft + 1)"
                            >+</button>
                        </div>
                    </div>

                    <input
                        data-testid="ui-font-size-slider"
                        type="range"
                        aria-label="UI font size"
                        class="w-full accent-[#1F1F1E] cursor-pointer"
                        :min="MIN_UI_FONT_SIZE"
                        :max="MAX_UI_FONT_SIZE"
                        step="1"
                        :value="uiDraft"
                        @input="appearance.setSize(Number(($event.target as HTMLInputElement).value))"
                    >

                    <div class="flex flex-wrap items-center gap-1.5">
                        <div class="flex flex-wrap gap-1.5" role="group" aria-label="UI font size presets">
                            <button
                                v-for="preset in uiSizePresets"
                                :key="preset.size"
                                type="button"
                                :data-ui-preset="preset.size"
                                :aria-pressed="uiDraft === preset.size"
                                :class="chipBtn(uiDraft === preset.size)"
                                @click="appearance.setSize(preset.size)"
                            >
                                {{ preset.size }}px · {{ preset.label }}
                            </button>
                        </div>
                        <button
                            type="button"
                            data-testid="ui-font-size-reset"
                            class="ml-auto flex items-center gap-1.5 h-[30px] px-2.5 rounded-[7px] border border-[#DEDCD6] bg-white text-[12px] text-[#3D3C39] cursor-pointer hover:bg-[#FAFAF8] disabled:opacity-40 disabled:cursor-default"
                            :disabled="isUiDefault"
                            @click="appearance.reset()"
                        >
                            <Icon name="rotate-cw" :size="12" />
                            Reset to default
                        </button>
                    </div>
                </div>
            </section>

            <section class="flex flex-col" aria-labelledby="editor-editing">
                <h3 id="editor-editing" :class="sectionHeading">EDITING</h3>

                <div :class="rowClass">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span :class="rowLabel">Format on save</span>
                        <span :class="rowDesc">Uses the project’s formatter, like ruff or prettier.</span>
                    </span>
                    <button
                        type="button"
                        role="switch"
                        data-testid="toggle-format-on-save"
                        aria-label="Format on save"
                        :aria-checked="draft.format_on_save"
                        :class="switchTrack(draft.format_on_save)"
                        @click="draft.format_on_save = !draft.format_on_save"
                    >
                        <span :class="switchKnob(draft.format_on_save)" />
                    </button>
                </div>

                <div :class="rowClass">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span :class="rowLabel">Auto-save</span>
                        <span :class="rowDesc">When unsaved edits are written to disk.</span>
                    </span>
                    <div role="radiogroup" aria-label="Auto-save" :class="segGroup">
                        <button
                            v-for="option in autoSaveOptions"
                            :key="option.value"
                            type="button"
                            role="radio"
                            :data-auto-save="option.value"
                            :aria-checked="draft.auto_save === option.value"
                            :class="segBtn(draft.auto_save === option.value)"
                            @click="draft.auto_save = option.value"
                        >
                            {{ option.label }}
                        </button>
                    </div>
                </div>
            </section>

            <section class="flex flex-col" aria-labelledby="editor-send-to-agent">
                <h3 id="editor-send-to-agent" :class="sectionHeading">SEND TO AGENT</h3>

                <div :class="rowClass">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span :class="rowLabel">Shortcut</span>
                        <span :class="rowDesc">Send the selected code to an agent.</span>
                    </span>
                    <select
                        data-testid="send-shortcut"
                        aria-label="Send to agent shortcut"
                        :class="[selectClass, 'font-mono']"
                        :value="draft.send_to_agent_shortcut"
                        @change="setShortcut(($event.target as HTMLSelectElement).value)"
                    >
                        <option v-for="shortcut in shortcutOptions" :key="shortcut" :value="shortcut">
                            {{ shortcut }}
                        </option>
                    </select>
                </div>

                <div :class="rowClass">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span :class="rowLabel">Send to</span>
                        <span :class="rowDesc">Which agent gets the selection.</span>
                    </span>
                    <div role="radiogroup" aria-label="Send to" :class="segGroup">
                        <button
                            v-for="option in sendTargetOptions"
                            :key="option.value"
                            type="button"
                            role="radio"
                            :data-send-target="option.value"
                            :aria-checked="draft.send_to_agent_target === option.value"
                            :class="segBtn(draft.send_to_agent_target === option.value)"
                            @click="draft.send_to_agent_target = option.value"
                        >
                            {{ option.label }}
                        </button>
                    </div>
                </div>

                <div :class="rowClass">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span :class="rowLabel">Include file path and line numbers</span>
                        <span :class="rowDesc">So the agent knows exactly where the code is.</span>
                    </span>
                    <button
                        type="button"
                        role="switch"
                        data-testid="toggle-send-include-path"
                        aria-label="Include file path and line numbers"
                        :aria-checked="draft.send_include_path"
                        :class="switchTrack(draft.send_include_path)"
                        @click="draft.send_include_path = !draft.send_include_path"
                    >
                        <span :class="switchKnob(draft.send_include_path)" />
                    </button>
                </div>
            </section>

            <section class="flex flex-col" aria-labelledby="editor-files" data-testid="file-filters">
                <h3 id="editor-files" :class="sectionHeading">FILES</h3>

                <div v-for="toggle in fileToggles" :key="toggle.key" :class="rowClass">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span :class="rowLabel">{{ toggle.label }}</span>
                        <span :class="rowDesc">{{ toggle.desc }}</span>
                    </span>
                    <button
                        type="button"
                        role="switch"
                        :data-filter="toggle.key"
                        :aria-label="toggle.label"
                        :aria-checked="draft[toggle.key]"
                        :aria-pressed="draft[toggle.key]"
                        :class="switchTrack(draft[toggle.key])"
                        @click="draft[toggle.key] = !draft[toggle.key]"
                    >
                        <span :class="switchKnob(draft[toggle.key])" />
                    </button>
                </div>

                <div class="flex flex-col gap-2 py-3.5 border-b border-[#F0EEEA]">
                    <div class="flex flex-col gap-[3px]">
                        <span id="hidden-patterns-label" :class="rowLabel">Hide patterns</span>
                        <span :class="rowDesc">
                            A glob matches a name. Include a "/" to match a path from the project root, or end with "/" to match folders only.
                        </span>
                    </div>
                    <TagInput
                        v-model="draft.hidden_patterns"
                        aria-labelledby="hidden-patterns-label"
                        placeholder="e.g. *.log, build/, docs/generated"
                        split-on-comma
                        :tag-color="color.accent"
                    />
                </div>
            </section>
        </div>
    </div>
</template>
