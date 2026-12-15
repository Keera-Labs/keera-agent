<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
    ALL_KEYBINDING_ACTIONS,
    canonicalizeOverrides,
    DEFAULT_KEYBINDING_BY_ID,
    eventToKeybinding,
    KEYBINDING_GROUPS,
    KEYBINDING_LABEL_BY_ID,
    type KeybindingActionId,
} from '@/keybindings/catalog'
import type { SettingsScope, SettingsSectionDefinition } from '@/pages/settings/registry'
import { useKeybindingsQuery } from '@/queries/keybindingsQuery'
import { useKeybindingsStore } from '@/stores/keybindingsStore'
import { useSettingsFormStore, type SettingsFormSaveState } from '@/stores/settingsFormStore'
import type { Project } from '@/types/type'

defineProps<{
    scope: SettingsScope
    project: Project | null
    section: SettingsSectionDefinition
}>()

type FilterMode = 'all' | 'changed'

const formStore = useSettingsFormStore()
const keybindingsStore = useKeybindingsStore()
const { overrides: serverOverrides, update } = useKeybindingsQuery()

const draft = ref<Record<string, string>>({})
const filter = ref<FilterMode>('all')
const searchQuery = ref('')
const recordingId = ref<KeybindingActionId | null>(null)
const recordButtonEl = ref<HTMLButtonElement | null>(null)
const saveState = ref<SettingsFormSaveState>('idle')
const error = ref('')

function setRecordButtonEl(el: unknown) {
    recordButtonEl.value = el instanceof HTMLButtonElement ? el : null
}

let previousServerJson = JSON.stringify(canonicalizeOverrides({}))

watch(
    serverOverrides,
    next => {
        const canonicalNext = canonicalizeOverrides(next)
        const nextJson = JSON.stringify(canonicalNext)
        const draftJson = JSON.stringify(canonicalizeOverrides(draft.value))
        if (draftJson === previousServerJson) {
            draft.value = { ...canonicalNext }
        }
        previousServerJson = nextJson
    },
    { immediate: true },
)

const isDirty = computed(
    () =>
        JSON.stringify(canonicalizeOverrides(draft.value))
        !== JSON.stringify(canonicalizeOverrides(serverOverrides.value)),
)

const effectiveMap = computed<Record<KeybindingActionId, string>>(() => {
    const map = {} as Record<KeybindingActionId, string>
    for (const action of ALL_KEYBINDING_ACTIONS) {
        map[action.id] = draft.value[action.id] ?? action.defaultBinding
    }
    return map
})

const filteredGroups = computed(() => {
    const query = searchQuery.value.trim().toLowerCase()
    const compactQuery = query.replace(/\s+/g, '')
    const currentEffective = effectiveMap.value

    return KEYBINDING_GROUPS.map(group => {
        const items = group.items
            .filter(action => {
                const changed = Boolean(draft.value[action.id])
                if (filter.value === 'changed' && !changed) return false
                if (!query) return true
                const binding = currentEffective[action.id]
                return (
                    group.title.toLowerCase().includes(query)
                    || action.label.toLowerCase().includes(query)
                    || binding.toLowerCase().replace(/\s+/g, '').includes(compactQuery)
                )
            })
            .map(action => {
                const binding = currentEffective[action.id]
                const conflictId = ALL_KEYBINDING_ACTIONS.find(
                    other => other.id !== action.id && currentEffective[other.id] === binding,
                )?.id
                return {
                    id: action.id,
                    label: action.label,
                    binding,
                    caps: binding.split(' '),
                    changed: Boolean(draft.value[action.id]),
                    recording: recordingId.value === action.id,
                    conflictLabel: conflictId ? `Also used by ${KEYBINDING_LABEL_BY_ID[conflictId]}` : '',
                }
            })
        return {
            id: group.id,
            title: group.title,
            items,
        }
    }).filter(group => group.items.length > 0)
})

function setOverride(actionId: KeybindingActionId, binding: string | null) {
    const next = { ...draft.value }
    if (!binding || binding === DEFAULT_KEYBINDING_BY_ID[actionId]) {
        delete next[actionId]
    } else {
        next[actionId] = binding
    }
    draft.value = next
    saveState.value = 'idle'
    error.value = ''
}

async function startRecording(actionId: KeybindingActionId) {
    recordingId.value = actionId
    keybindingsStore.setRecording(true)
    await nextTick()
    recordButtonEl.value?.focus()
}

function cancelRecording() {
    recordingId.value = null
    keybindingsStore.setRecording(false)
}

function onRecordKeyDown(actionId: KeybindingActionId, event: KeyboardEvent) {
    event.preventDefault()
    event.stopPropagation()
    if (event.key === 'Escape') {
        cancelRecording()
        return
    }
    const recorded = eventToKeybinding(event)
    if (!recorded) return
    setOverride(actionId, recorded)
    cancelRecording()
}

function resetAction(actionId: KeybindingActionId) {
    setOverride(actionId, null)
}

async function save() {
    saveState.value = 'saving'
    error.value = ''
    try {
        const saved = await update.mutateAsync(draft.value)
        const canonicalSaved = canonicalizeOverrides(saved)
        draft.value = { ...canonicalSaved }
        previousServerJson = JSON.stringify(canonicalSaved)
        saveState.value = 'saved'
    } catch (err) {
        error.value = err instanceof Error ? err.message : 'Failed to save keybindings'
        saveState.value = 'error'
    }
}

function discard() {
    const canonicalServer = canonicalizeOverrides(serverOverrides.value)
    draft.value = { ...canonicalServer }
    previousServerJson = JSON.stringify(canonicalServer)
    cancelRecording()
    saveState.value = 'idle'
    error.value = ''
}

let unregister: (() => void) | null = null

onMounted(() => {
    unregister = formStore.register({
        id: 'keybindings',
        dirty: () => isDirty.value,
        saveState: () => saveState.value,
        error: () => error.value,
        save,
        discard,
    })
})

onBeforeUnmount(() => {
    cancelRecording()
    unregister?.()
})
</script>

<template>
    <div
        class="flex-1 min-w-0 overflow-auto flex flex-col gap-[22px] px-9 pt-[26px] pb-[30px]"
        data-testid="keybindings-section"
    >
        <div class="flex items-end gap-4">
            <div class="flex-1 flex flex-col gap-1">
                <h2 class="m-0 text-[20px] font-bold tracking-[-0.01em] text-[#1F1F1E]">
                    Keybindings
                </h2>
                <p class="m-0 text-[13px] text-[#6B6A66]">
                    Click a shortcut, then press the new keys. Esc cancels. Press
                    <span class="font-mono text-[12px]">⌘K</span>
                    anywhere to find any action.
                </p>
            </div>

            <div
                role="radiogroup"
                aria-label="Show"
                class="flex gap-0.5 p-[3px] rounded-[9px] bg-[#F2F1EE]"
            >
                <button
                    type="button"
                    role="radio"
                    :aria-checked="filter === 'all'"
                    data-testid="keybindings-filter-all"
                    :class="[
                        'h-[30px] px-3 rounded-[7px] text-[12.5px] cursor-pointer transition-colors',
                        filter === 'all'
                            ? 'bg-white text-[#1F1F1E] font-semibold shadow-[0_1px_2px_rgba(0,0,0,0.06)]'
                            : 'bg-transparent text-[#6B6A66] font-normal hover:text-[#1F1F1E]',
                    ]"
                    @click="filter = 'all'"
                >
                    All
                </button>
                <button
                    type="button"
                    role="radio"
                    :aria-checked="filter === 'changed'"
                    data-testid="keybindings-filter-changed"
                    :class="[
                        'h-[30px] px-3 rounded-[7px] text-[12.5px] cursor-pointer transition-colors',
                        filter === 'changed'
                            ? 'bg-white text-[#1F1F1E] font-semibold shadow-[0_1px_2px_rgba(0,0,0,0.06)]'
                            : 'bg-transparent text-[#6B6A66] font-normal hover:text-[#1F1F1E]',
                    ]"
                    @click="filter = 'changed'"
                >
                    Changed
                </button>
            </div>

            <input
                v-model="searchQuery"
                type="search"
                aria-label="Search shortcuts"
                placeholder="Search actions or keys"
                data-testid="keybindings-search"
                class="w-[220px] h-9 box-border px-3 border border-[#E2E0DA] rounded-lg bg-white text-[13px] text-[#1F1F1E] outline-[#1F1F1E]"
            />
        </div>

        <section
            v-for="group in filteredGroups"
            :key="group.id"
            class="flex flex-col"
            :data-testid="`keybindings-group-${group.id}`"
        >
            <h3 class="m-0 mb-1 text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                {{ group.title }}
            </h3>
            <div
                v-for="item in group.items"
                :key="item.id"
                class="flex items-center gap-4 min-h-[44px] border-b border-[#F0EEEA]"
                :data-testid="`keybinding-row-${item.id}`"
                :data-changed="item.changed ? 'true' : 'false'"
            >
                <span class="flex-1 min-w-0 flex flex-col gap-0.5 py-2">
                    <span class="text-[13.5px] text-[#1F1F1E]">{{ item.label }}</span>
                    <span
                        v-if="item.conflictLabel"
                        class="text-[12px] text-[#B42318]"
                        :data-testid="`keybinding-conflict-${item.id}`"
                    >
                        ⚠ {{ item.conflictLabel }}
                    </span>
                </span>

                <template v-if="item.recording">
                    <button
                        :ref="setRecordButtonEl"
                        type="button"
                        :data-testid="`keybinding-recorder-${item.id}`"
                        class="h-[30px] min-w-[150px] px-3 border-[1.5px] border-[#1F1F1E] rounded-lg bg-white text-[#6B6A66] text-[12.5px] cursor-text"
                        @keydown="onRecordKeyDown(item.id, $event)"
                    >
                        Press keys…
                    </button>
                    <button
                        type="button"
                        :data-testid="`keybinding-cancel-${item.id}`"
                        class="h-[30px] px-2.5 border-0 rounded-[7px] bg-transparent text-[#6B6A66] text-[12.5px] cursor-pointer hover:text-[#1F1F1E]"
                        @click="cancelRecording"
                    >
                        Cancel
                    </button>
                </template>

                <template v-else>
                    <button
                        type="button"
                        :aria-label="`Change shortcut for ${item.label}`"
                        title="Click to change"
                        :data-testid="`keybinding-trigger-${item.id}`"
                        class="inline-flex items-center gap-1 h-8 pl-1.5 pr-2 border border-[#ECEAE5] rounded-lg bg-[#FAFAF8] cursor-pointer hover:border-[#D5D3CC]"
                        @click="startRecording(item.id)"
                    >
                        <span
                            v-for="(cap, capIndex) in item.caps"
                            :key="`${item.id}-${capIndex}`"
                            :class="[
                                'min-w-[22px] h-6 box-border px-1.5 inline-flex items-center justify-center border border-[#E2E0DA] border-b-2 rounded-[6px] text-[#3D3C39] text-[12px] font-medium font-mono',
                                item.changed ? 'bg-[#FFF6DB]' : 'bg-white',
                            ]"
                        >
                            {{ cap }}
                        </span>
                        <svg
                            width="13"
                            height="13"
                            viewBox="0 0 24 24"
                            fill="none"
                            stroke="#9A9893"
                            stroke-width="2"
                            stroke-linecap="round"
                            stroke-linejoin="round"
                            aria-hidden="true"
                            class="ml-1"
                        >
                            <path d="M4 20h4L19 9l-4-4L4 16z" />
                        </svg>
                    </button>
                    <span class="flex-none w-12 text-right">
                        <button
                            v-if="item.changed"
                            type="button"
                            :data-testid="`keybinding-reset-${item.id}`"
                            class="p-0 border-0 bg-transparent text-[#6B6A66] text-[12px] underline underline-offset-[3px] cursor-pointer hover:text-[#1F1F1E]"
                            @click="resetAction(item.id)"
                        >
                            Reset
                        </button>
                    </span>
                </template>
            </div>
        </section>

        <p
            v-if="filteredGroups.length === 0"
            class="m-0 text-[13px] text-[#6B6A66]"
            data-testid="keybindings-empty"
        >
            No shortcuts match.
        </p>
    </div>
</template>
