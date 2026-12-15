<script setup lang="ts">
import type * as Monaco from 'monaco-editor'
import { storeToRefs } from 'pinia'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Icon from '@/components/ui/Icon.vue'
import { useMarkdownViewMode } from '@/composables/useMarkdownViewMode'
import { isMarkdownPath } from '@/editor/markdown'
import { loadMonaco, type MonacoApi, type TextModel } from '@/editor/monaco'
import MarkdownPreview from '@/layouts/editor/MarkdownPreview.vue'
import MarkdownViewToggle from '@/layouts/editor/MarkdownViewToggle.vue'
import { SAVE_STATUS_LABEL, saveStatus, useEditorStore } from '@/stores/editorStore'
import { useEditorSettingsStore } from '@/stores/editorSettingsStore'
import AskLinesPopover from './AskLinesPopover.vue'
import { agentQuestionMessage, codeSnippet, linesLabel } from './lineSelection'
import { useAskAgent } from './useAskAgent'
import { useLineSelection } from './useLineSelection'

const editorStore = useEditorStore()
const { activeTab } = storeToRefs(editorStore)
const editorSettings = useEditorSettingsStore()
const { editorOptions, font, monacoTheme, saved: savedEditorSettings } = storeToRefs(editorSettings)

const host = ref<HTMLElement | null>(null)
const viewport = ref<HTMLElement | null>(null)
const lines = useLineSelection(viewport)
const { selection, anchor, dragging } = lines
const asking = useAskAgent(() => (activeTab.value ? { projectId: activeTab.value.projectId, worktree: null } : null), selection)
const { owner, status: askStatus, error: askError } = asking
const popover = ref<InstanceType<typeof AskLinesPopover> | null>(null)

watch(dragging, isDragging => {
    if (!isDragging) popover.value?.focus()
})

function ask(question: string) {
    const tab = activeTab.value
    const current = selection.value
    const model = editor?.getModel()
    if (!tab || !current || !model) return
    asking.send(agentQuestionMessage({
        path: tab.path,
        worktree: null,
        selection: current,
        snippet: codeSnippet(current, model.getLinesContent()),
        question,
        language: model.getLanguageId(),
        includePath: savedEditorSettings.value.send_include_path,
    }))
}

let editor: Monaco.editor.IStandaloneCodeEditor | null = null
let monacoApi: MonacoApi | null = null
let unmounted = false
// One editor is shared by all tabs, so each model's cursor and scroll are kept here.
const viewStates = new WeakMap<TextModel, Monaco.editor.ICodeEditorViewState | null>()

function showActiveModel() {
    if (!editor) return
    const previous = editor.getModel()
    if (previous && !previous.isDisposed()) viewStates.set(previous, editor.saveViewState())
    const next = activeTab.value ? editorStore.modelFor(activeTab.value) : null
    if (next === previous) return
    lines.clear()
    editor.setModel(next)
    if (!next) return
    const state = viewStates.get(next)
    if (state) editor.restoreViewState(state)
    editor.focus()
}

onMounted(async () => {
    const monaco = await loadMonaco()
    if (unmounted || !host.value) return
    monacoApi = monaco
    editor = monaco.editor.create(host.value, {
        model: null,
        theme: monacoTheme.value,
        automaticLayout: true,
        ...editorOptions.value,
        scrollBeyondLastLine: false,
    })
    lines.attach(monaco, { modified: editor })
    remeasureWhenLoaded(font.value)
    editor.onDidBlurEditorText(() => {
        if (savedEditorSettings.value.auto_save === 'off') return
        const tab = activeTab.value
        if (tab) editorStore.flush(tab.projectId, tab.path)
    })
    showActiveModel()
})

watch(activeTab, showActiveModel)

const markdownMode = useMarkdownViewMode('files', 'preview')
const isMarkdown = computed(() => !!activeTab.value && isMarkdownPath(activeTab.value.path))
const showPreview = computed(() => isMarkdown.value && markdownMode.value === 'preview')
const previewSource = ref('')

watch([activeTab, showPreview], (_, __, onCleanup) => {
    const model = showPreview.value && activeTab.value ? editorStore.modelFor(activeTab.value) : null
    if (!model) return
    previewSource.value = model.getValue()
    const listener = model.onDidChangeContent(() => { previewSource.value = model.getValue() })
    onCleanup(() => listener.dispose())
}, { immediate: true })

watch(showPreview, (preview, wasPreview) => {
    lines.clear()
    if (wasPreview && !preview) editor?.focus()
}, { flush: 'post' })

// Monaco caches glyph widths; if the face arrives after they were taken, stale
// measurements misplace the cursor and selections until they are re-taken.
function remeasureWhenLoaded({ fontFamily, fontSize }: { fontFamily: string; fontSize: number }) {
    document.fonts
        .load(`${fontSize}px ${fontFamily}`)
        .then(() => monacoApi?.editor.remeasureFonts(), () => {})
}

watch(editorOptions, next => {
    editor?.updateOptions(next)
    const model = editor?.getModel()
    if (model && !next.detectIndentation) model.updateOptions({ tabSize: next.tabSize })
})

watch(font, next => {
    remeasureWhenLoaded(next)
})

watch(monacoTheme, theme => {
    monacoApi?.editor.setTheme(theme)
})

// Capture phase: runs before Monaco's own key handling and outside it too, so
// the save shortcut works wherever focus is while a file is shown.
function onKeyDown(e: KeyboardEvent) {
    const tab = activeTab.value
    if (!tab || !(e.metaKey || e.ctrlKey) || e.key.toLowerCase() !== 's') return
    e.preventDefault()
    e.stopPropagation()
    editorStore.save(tab.projectId, tab.path)
}

window.addEventListener('keydown', onKeyDown, true)
onBeforeUnmount(() => {
    unmounted = true
    window.removeEventListener('keydown', onKeyDown, true)
    editor?.dispose()
    editor = null
})

const bannerButton = 'h-6 px-2 rounded border text-ui-12 cursor-pointer'
</script>

<template>
    <section class="absolute inset-0 z-10 flex flex-col bg-white" aria-label="Editor">
        <div v-if="activeTab" class="flex items-center gap-2 h-7 px-3 shrink-0 border-b border-stroke text-ui-12 text-zinc-500">
            <span class="truncate font-mono" data-testid="editor-path">{{ activeTab.path }}</span>
            <MarkdownViewToggle v-if="isMarkdown" v-model="markdownMode" class="ml-2" />
            <span
                data-testid="editor-save-status"
                :data-status="saveStatus(activeTab)"
                :class="['shrink-0 ml-auto', {
                    'text-danger': saveStatus(activeTab) === 'error',
                    'text-amber-700': saveStatus(activeTab) === 'conflict',
                }]"
            >
                {{ SAVE_STATUS_LABEL[saveStatus(activeTab)] }}
            </span>
        </div>

        <div
            v-if="activeTab?.conflict"
            role="alert"
            data-testid="editor-conflict"
            class="flex items-center gap-2 px-3 py-1.5 shrink-0 border-b border-amber-200 bg-amber-50 text-ui-12 text-amber-900"
        >
            <Icon name="info" :size="13" class="shrink-0" />
            <span class="flex-1">{{ activeTab.name }} changed on disk since you opened it. Your changes were not saved.</span>
            <button
                type="button"
                :class="[bannerButton, 'border-amber-300 bg-white hover:bg-amber-100']"
                @click="editorStore.resolveConflict(activeTab.projectId, activeTab.path, 'reload')"
            >
                Reload from disk
            </button>
            <button
                type="button"
                :class="[bannerButton, 'border-amber-600 bg-amber-600 text-white hover:bg-amber-700']"
                @click="editorStore.resolveConflict(activeTab.projectId, activeTab.path, 'overwrite')"
            >
                Overwrite
            </button>
        </div>

        <div
            v-else-if="activeTab?.error"
            role="alert"
            data-testid="editor-error"
            class="flex items-center gap-2 px-3 py-1.5 shrink-0 border-b border-red-200 bg-red-50 text-ui-12 text-danger"
        >
            <Icon name="info" :size="13" class="shrink-0" />
            <span class="flex-1">Could not save {{ activeTab.name }}: {{ activeTab.error }}</span>
            <button type="button" aria-label="Dismiss" class="p-0.5 rounded hover:bg-red-100 cursor-pointer" @click="activeTab.error = null">
                <Icon name="x" :size="12" />
            </button>
        </div>

        <MarkdownPreview v-if="showPreview" :source="previewSource" />
        <div v-show="!showPreview" ref="viewport" class="relative flex-1 min-h-0">
            <div ref="host" class="absolute inset-0" />
            <AskLinesPopover
                v-if="activeTab && selection && anchor"
                ref="popover"
                :style="{ top: `${anchor.top}px`, left: `${anchor.left}px`, width: `${anchor.width}px` }"
                :label="linesLabel(selection)"
                :file-name="activeTab.name"
                :agent-name="owner?.name ?? null"
                :status="askStatus"
                :error="askError"
                @send="ask"
                @close="lines.clear()"
            />
        </div>
    </section>
</template>
