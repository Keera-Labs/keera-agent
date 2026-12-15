<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import {
    type GeneralSettings,
    type IdleStopOption,
    type JsonObject,
    type NotifyOnSettings,
    type OnAgentQuestionOption,
    type OnLaunchOption,
    useGeneralSettings,
} from '@/queries/generalSettingsQuery'
import { type SettingsFormSaveState, useSettingsFormStore } from '@/stores/settingsFormStore'

const LAUNCH_OPTIONS: { value: OnLaunchOption; label: string }[] = [
    { value: 'last_workspace', label: 'Last workspace' },
    { value: 'tasks', label: 'Tasks' },
    { value: 'inbox', label: 'Inbox' },
]

const MAX_AGENTS_OPTIONS = [2, 3, 5, 8] as const

const ON_ASK_OPTIONS: { value: OnAgentQuestionOption; label: string }[] = [
    { value: 'wait', label: 'Wait for me' },
    { value: 'continue_30m', label: 'Continue after 30 min' },
]

const IDLE_STOP_OPTIONS: { value: IdleStopOption; label: string }[] = [
    { value: '15', label: '15 min' },
    { value: '30', label: '30 min' },
    { value: 'never', label: 'Never' },
]

const NOTIFY_OPTIONS: { key: keyof NotifyOnSettings; label: string }[] = [
    { key: 'agent_asks', label: 'Agent asks' },
    { key: 'task_done', label: 'Task done' },
    { key: 'task_failed', label: 'Task fails' },
    { key: 'pr_ready', label: 'PR ready' },
]

const { settings, save, exportSettings, importSettings, resetSettings, importing, resetting } =
    useGeneralSettings()
const formStore = useSettingsFormStore()

const draft = reactive<Omit<GeneralSettings, 'app_version'>>({
    on_launch: settings.value.on_launch,
    restore_sessions: settings.value.restore_sessions,
    max_agents_running: settings.value.max_agents_running,
    on_agent_question: settings.value.on_agent_question,
    idle_stop_minutes: settings.value.idle_stop_minutes,
    notify_on: { ...settings.value.notify_on },
    notification_sound: settings.value.notification_sound,
    projects_folder: settings.value.projects_folder,
    default_base_branch: settings.value.default_base_branch,
    auto_clean_worktrees: settings.value.auto_clean_worktrees,
})

const saveState = ref<SettingsFormSaveState>('idle')
const saveError = ref('')
const dataNotice = ref('')
const dataError = ref('')
const confirmingReset = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)

function syncFromServer(source: GeneralSettings) {
    draft.on_launch = source.on_launch
    draft.restore_sessions = source.restore_sessions
    draft.max_agents_running = source.max_agents_running
    draft.on_agent_question = source.on_agent_question
    draft.idle_stop_minutes = source.idle_stop_minutes
    draft.notify_on = { ...source.notify_on }
    draft.notification_sound = source.notification_sound
    draft.projects_folder = source.projects_folder
    draft.default_base_branch = source.default_base_branch
    draft.auto_clean_worktrees = source.auto_clean_worktrees
}

function draftMatches(source: GeneralSettings): boolean {
    return (
        draft.on_launch === source.on_launch &&
        draft.restore_sessions === source.restore_sessions &&
        draft.max_agents_running === source.max_agents_running &&
        draft.on_agent_question === source.on_agent_question &&
        draft.idle_stop_minutes === source.idle_stop_minutes &&
        draft.notify_on.agent_asks === source.notify_on.agent_asks &&
        draft.notify_on.task_done === source.notify_on.task_done &&
        draft.notify_on.task_failed === source.notify_on.task_failed &&
        draft.notify_on.pr_ready === source.notify_on.pr_ready &&
        draft.notification_sound === source.notification_sound &&
        draft.projects_folder.trim() === source.projects_folder &&
        draft.default_base_branch.trim() === source.default_base_branch &&
        draft.auto_clean_worktrees === source.auto_clean_worktrees
    )
}

const isDirty = computed(() => !draftMatches(settings.value))

watch(
    settings,
    (next, prev) => {
        if (!prev || draftMatches(prev)) {
            syncFromServer(next)
        }
    },
    { deep: true },
)

async function saveChanges() {
    saveState.value = 'saving'
    saveError.value = ''
    try {
        const updated = await save({
            on_launch: draft.on_launch,
            restore_sessions: draft.restore_sessions,
            max_agents_running: draft.max_agents_running,
            on_agent_question: draft.on_agent_question,
            idle_stop_minutes: draft.idle_stop_minutes,
            notify_on: { ...draft.notify_on },
            notification_sound: draft.notification_sound,
            projects_folder: draft.projects_folder.trim(),
            default_base_branch: draft.default_base_branch.trim(),
            auto_clean_worktrees: draft.auto_clean_worktrees,
        })
        syncFromServer(updated)
        saveState.value = 'saved'
    } catch (err) {
        saveState.value = 'error'
        saveError.value = err instanceof Error ? err.message : 'Failed to save general settings'
        throw err
    }
}

function discardChanges() {
    saveError.value = ''
    saveState.value = 'idle'
    syncFromServer(settings.value)
}

function toggleNotify(key: keyof NotifyOnSettings) {
    draft.notify_on[key] = !draft.notify_on[key]
}

async function handleExport() {
    dataNotice.value = ''
    dataError.value = ''
    try {
        const payload = await exportSettings()
        const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
        const url = URL.createObjectURL(blob)
        const link = document.createElement('a')
        link.href = url
        link.download = 'keera-settings.json'
        document.body.appendChild(link)
        link.click()
        link.remove()
        URL.revokeObjectURL(url)
        dataNotice.value = 'Settings exported to keera-settings.json.'
    } catch (err) {
        dataError.value = err instanceof Error ? err.message : 'Could not export settings.'
    }
}

function triggerImport() {
    dataNotice.value = ''
    dataError.value = ''
    fileInput.value?.click()
}

function extractImportedSettings(parsed: unknown): JsonObject | null {
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return null
    const record = parsed as Record<string, unknown>
    if (record.settings && typeof record.settings === 'object' && !Array.isArray(record.settings)) {
        return record.settings as JsonObject
    }
    if (record.data && typeof record.data === 'object' && !Array.isArray(record.data)) {
        const inner = record.data as Record<string, unknown>
        if (inner.settings && typeof inner.settings === 'object' && !Array.isArray(inner.settings)) {
            return inner.settings as JsonObject
        }
    }
    return null
}

async function handleImportFile(event: Event) {
    const input = event.target as HTMLInputElement
    const file = input.files?.[0]
    input.value = ''
    if (!file) return

    dataNotice.value = ''
    dataError.value = ''
    try {
        const text = await file.text()
        const parsed = JSON.parse(text)
        const extracted = extractImportedSettings(parsed)
        if (!extracted) {
            dataError.value = 'Invalid settings file: expected a JSON object with a "settings" key.'
            return
        }
        const result = await importSettings(extracted)
        syncFromServer(result.general)
        dataNotice.value = `Imported ${result.imported_keys.length} setting group(s).`
    } catch (err) {
        dataError.value = err instanceof Error ? err.message : 'Could not import settings.'
    }
}

async function handleConfirmReset() {
    dataNotice.value = ''
    dataError.value = ''
    try {
        const defaults = await resetSettings()
        syncFromServer(defaults)
        confirmingReset.value = false
        dataNotice.value = 'General settings reset to defaults.'
    } catch (err) {
        dataError.value = err instanceof Error ? err.message : 'Could not reset settings.'
    }
}

let unregister: (() => void) | null = null

onMounted(() => {
    unregister = formStore.register({
        id: 'general',
        dirty: () => isDirty.value,
        saveState: () => saveState.value,
        error: () => saveError.value,
        save: saveChanges,
        discard: discardChanges,
    })
})

onBeforeUnmount(() => {
    unregister?.()
})
</script>

<template>
    <div
        data-testid="settings-general-section"
        class="flex-1 min-h-0 overflow-y-auto px-9 py-[26px]"
    >
        <div class="max-w-[760px] flex flex-col gap-[30px]">
            <div class="flex flex-col gap-1">
                <h2 class="m-0 text-[20px] font-bold tracking-[-0.01em] text-[#1F1F1E]">General</h2>
                <p class="m-0 text-[13px] text-[#6B6A66]">
                    App-wide basics: startup, agent limits, notifications and your data.
                </p>
            </div>

            <section class="flex flex-col">
                <h3 class="m-0 mb-1 text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                    STARTUP
                </h3>

                <div class="flex items-center gap-5 py-3.5 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span class="text-[13.5px] font-semibold text-[#1F1F1E]">On launch, open</span>
                        <span class="text-[12.5px] text-[#6B6A66]">What you see when Keera starts.</span>
                    </span>
                    <div
                        role="radiogroup"
                        aria-label="On launch, open"
                        class="shrink-0 flex gap-0.5 p-[3px] rounded-[9px] bg-[#F2F1EE]"
                    >
                        <button
                            v-for="option in LAUNCH_OPTIONS"
                            :key="option.value"
                            type="button"
                            role="radio"
                            :aria-checked="draft.on_launch === option.value"
                            :data-testid="`general-launch-${option.value}`"
                            :class="[
                                'h-[30px] px-3 inline-flex items-center border-0 rounded-[7px] text-[12.5px] cursor-pointer',
                                draft.on_launch === option.value
                                    ? 'bg-white text-[#1F1F1E] font-semibold shadow-[0_1px_2px_rgba(20,20,19,0.12)]'
                                    : 'bg-transparent text-[#5F5E5A]',
                            ]"
                            @click="draft.on_launch = option.value"
                        >
                            {{ option.label }}
                        </button>
                    </div>
                </div>

                <div class="flex items-center gap-5 py-3.5 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span class="text-[13.5px] font-semibold text-[#1F1F1E]">
                            Restore agent tabs and terminals
                        </span>
                        <span class="text-[12.5px] text-[#6B6A66]">
                            Reopen what was open when you quit.
                        </span>
                    </span>
                    <button
                        type="button"
                        role="switch"
                        :aria-checked="draft.restore_sessions"
                        aria-label="Restore agent tabs and terminals"
                        data-testid="general-restore-sessions"
                        :class="[
                            'relative shrink-0 w-[38px] h-[22px] rounded-full border-0 cursor-pointer transition-colors p-0',
                            draft.restore_sessions ? 'bg-[#1F1F1E]' : 'bg-[#DEDCD6]',
                        ]"
                        @click="draft.restore_sessions = !draft.restore_sessions"
                    >
                        <span
                            :class="[
                                'absolute top-[2px] w-[18px] h-[18px] rounded-full bg-white shadow-[0_1px_2px_rgba(20,20,19,0.2)] transition-transform',
                                draft.restore_sessions ? 'left-[18px]' : 'left-[2px]',
                            ]"
                        />
                    </button>
                </div>
            </section>

            <section class="flex flex-col">
                <h3 class="m-0 mb-1 text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                    AGENTS
                </h3>

                <div class="flex items-center gap-5 py-3.5 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span class="text-[13.5px] font-semibold text-[#1F1F1E]">
                            Agents running at once
                        </span>
                        <span class="text-[12.5px] text-[#6B6A66]">
                            Across all projects. A project can set its own lower limit.
                        </span>
                    </span>
                    <div
                        role="radiogroup"
                        aria-label="Agents running at once"
                        class="shrink-0 flex gap-0.5 p-[3px] rounded-[9px] bg-[#F2F1EE]"
                    >
                        <button
                            v-for="count in MAX_AGENTS_OPTIONS"
                            :key="count"
                            type="button"
                            role="radio"
                            :aria-checked="draft.max_agents_running === count"
                            :data-testid="`general-max-agents-${count}`"
                            :class="[
                                'h-[30px] px-3 inline-flex items-center border-0 rounded-[7px] text-[12.5px] cursor-pointer',
                                draft.max_agents_running === count
                                    ? 'bg-white text-[#1F1F1E] font-semibold shadow-[0_1px_2px_rgba(20,20,19,0.12)]'
                                    : 'bg-transparent text-[#5F5E5A]',
                            ]"
                            @click="draft.max_agents_running = count"
                        >
                            {{ count }}
                        </button>
                    </div>
                </div>

                <div class="flex items-center gap-5 py-3.5 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span class="text-[13.5px] font-semibold text-[#1F1F1E]">
                            When an agent asks a question
                        </span>
                        <span class="text-[12.5px] text-[#6B6A66]">
                            Waiting is safest; continuing uses the agent’s suggested answer.
                        </span>
                    </span>
                    <div
                        role="radiogroup"
                        aria-label="When an agent asks a question"
                        class="shrink-0 flex gap-0.5 p-[3px] rounded-[9px] bg-[#F2F1EE]"
                    >
                        <button
                            v-for="option in ON_ASK_OPTIONS"
                            :key="option.value"
                            type="button"
                            role="radio"
                            :aria-checked="draft.on_agent_question === option.value"
                            :data-testid="`general-on-ask-${option.value}`"
                            :class="[
                                'h-[30px] px-3 inline-flex items-center border-0 rounded-[7px] text-[12.5px] cursor-pointer',
                                draft.on_agent_question === option.value
                                    ? 'bg-white text-[#1F1F1E] font-semibold shadow-[0_1px_2px_rgba(20,20,19,0.12)]'
                                    : 'bg-transparent text-[#5F5E5A]',
                            ]"
                            @click="draft.on_agent_question = option.value"
                        >
                            {{ option.label }}
                        </button>
                    </div>
                </div>

                <div class="flex items-center gap-5 py-3.5 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span class="text-[13.5px] font-semibold text-[#1F1F1E]">
                            Stop idle agents after
                        </span>
                        <span class="text-[12.5px] text-[#6B6A66]">
                            Frees up slots and usage.
                        </span>
                    </span>
                    <div
                        role="radiogroup"
                        aria-label="Stop idle agents after"
                        class="shrink-0 flex gap-0.5 p-[3px] rounded-[9px] bg-[#F2F1EE]"
                    >
                        <button
                            v-for="option in IDLE_STOP_OPTIONS"
                            :key="option.value"
                            type="button"
                            role="radio"
                            :aria-checked="draft.idle_stop_minutes === option.value"
                            :data-testid="`general-idle-stop-${option.value}`"
                            :class="[
                                'h-[30px] px-3 inline-flex items-center border-0 rounded-[7px] text-[12.5px] cursor-pointer',
                                draft.idle_stop_minutes === option.value
                                    ? 'bg-white text-[#1F1F1E] font-semibold shadow-[0_1px_2px_rgba(20,20,19,0.12)]'
                                    : 'bg-transparent text-[#5F5E5A]',
                            ]"
                            @click="draft.idle_stop_minutes = option.value"
                        >
                            {{ option.label }}
                        </button>
                    </div>
                </div>
            </section>

            <section class="flex flex-col">
                <h3 class="m-0 mb-1 text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                    NOTIFICATIONS
                </h3>

                <div class="flex items-center gap-5 py-3.5 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span class="text-[13.5px] font-semibold text-[#1F1F1E]">Notify me when</span>
                        <span class="text-[12.5px] text-[#6B6A66]">Browser and local notifications.</span>
                    </span>
                    <div class="shrink-0 flex gap-1.5 flex-wrap">
                        <button
                            v-for="item in NOTIFY_OPTIONS"
                            :key="item.key"
                            type="button"
                            :aria-pressed="draft.notify_on[item.key]"
                            :data-testid="`general-notify-${item.key}`"
                            :class="[
                                'h-[30px] px-2.5 rounded-[7px] text-[12.5px] cursor-pointer border',
                                draft.notify_on[item.key]
                                    ? 'border-[#1F1F1E] bg-[#1F1F1E] text-white'
                                    : 'border-[#DEDCD6] bg-white text-[#3D3C39]',
                            ]"
                            @click="toggleNotify(item.key)"
                        >
                            {{ item.label }}
                        </button>
                    </div>
                </div>

                <div class="flex items-center gap-5 py-3.5 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span class="text-[13.5px] font-semibold text-[#1F1F1E]">Sound</span>
                        <span class="text-[12.5px] text-[#6B6A66]">
                            Play a sound with notifications.
                        </span>
                    </span>
                    <button
                        type="button"
                        role="switch"
                        :aria-checked="draft.notification_sound"
                        aria-label="Sound"
                        data-testid="general-notification-sound"
                        :class="[
                            'relative shrink-0 w-[38px] h-[22px] rounded-full border-0 cursor-pointer transition-colors p-0',
                            draft.notification_sound ? 'bg-[#1F1F1E]' : 'bg-[#DEDCD6]',
                        ]"
                        @click="draft.notification_sound = !draft.notification_sound"
                    >
                        <span
                            :class="[
                                'absolute top-[2px] w-[18px] h-[18px] rounded-full bg-white shadow-[0_1px_2px_rgba(20,20,19,0.2)] transition-transform',
                                draft.notification_sound ? 'left-[18px]' : 'left-[2px]',
                            ]"
                        />
                    </button>
                </div>
            </section>

            <section class="flex flex-col">
                <h3 class="m-0 mb-1 text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                    WORKSPACE
                </h3>

                <div class="flex items-center gap-5 py-3.5 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <label
                            for="general-projects-folder"
                            class="text-[13.5px] font-semibold text-[#1F1F1E]"
                        >
                            Projects folder
                        </label>
                        <span class="text-[12.5px] text-[#6B6A66]">
                            Where new projects and clones go.
                        </span>
                    </span>
                    <input
                        id="general-projects-folder"
                        v-model="draft.projects_folder"
                        data-testid="general-projects-folder"
                        type="text"
                        class="shrink-0 w-[220px] h-[34px] px-2.5 border border-[#E2E0DA] rounded-[8px] bg-white font-mono text-[12.5px] text-[#1F1F1E] outline-none focus:border-[#1F1F1E]"
                    >
                </div>

                <div class="flex items-center gap-5 py-3.5 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <label
                            for="general-default-base-branch"
                            class="text-[13.5px] font-semibold text-[#1F1F1E]"
                        >
                            Default base branch
                        </label>
                        <span class="text-[12.5px] text-[#6B6A66]">
                            Inherited by projects unless they set a custom base branch.
                        </span>
                    </span>
                    <input
                        id="general-default-base-branch"
                        v-model="draft.default_base_branch"
                        data-testid="general-default-base-branch"
                        type="text"
                        class="shrink-0 w-[220px] h-[34px] px-2.5 border border-[#E2E0DA] rounded-[8px] bg-white font-mono text-[12.5px] text-[#1F1F1E] outline-none focus:border-[#1F1F1E]"
                    >
                </div>

                <div class="flex items-center gap-5 py-3.5 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span class="text-[13.5px] font-semibold text-[#1F1F1E]">
                            Remove merged worktrees
                        </span>
                        <span class="text-[12.5px] text-[#6B6A66]">
                            Delete a worktree once its branch is merged.
                        </span>
                    </span>
                    <button
                        type="button"
                        role="switch"
                        :aria-checked="draft.auto_clean_worktrees"
                        aria-label="Remove merged worktrees"
                        data-testid="general-auto-clean-worktrees"
                        :class="[
                            'relative shrink-0 w-[38px] h-[22px] rounded-full border-0 cursor-pointer transition-colors p-0',
                            draft.auto_clean_worktrees ? 'bg-[#1F1F1E]' : 'bg-[#DEDCD6]',
                        ]"
                        @click="draft.auto_clean_worktrees = !draft.auto_clean_worktrees"
                    >
                        <span
                            :class="[
                                'absolute top-[2px] w-[18px] h-[18px] rounded-full bg-white shadow-[0_1px_2px_rgba(20,20,19,0.2)] transition-transform',
                                draft.auto_clean_worktrees ? 'left-[18px]' : 'left-[2px]',
                            ]"
                        />
                    </button>
                </div>
            </section>

            <section class="flex flex-col">
                <h3 class="m-0 mb-1 text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                    DATA
                </h3>

                <div class="flex items-center gap-5 py-3.5 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span class="text-[13.5px] font-semibold text-[#1F1F1E]">Settings</span>
                        <span class="text-[12.5px] text-[#6B6A66]">
                            Move your setup to another machine.
                        </span>
                    </span>
                    <div class="shrink-0 flex gap-1.5">
                        <input
                            ref="fileInput"
                            data-testid="general-import-file"
                            type="file"
                            accept="application/json,.json"
                            class="hidden"
                            @change="handleImportFile"
                        >
                        <button
                            type="button"
                            data-testid="general-export-button"
                            class="h-8 px-3 border border-[#DEDCD6] rounded-[8px] bg-white text-[#1F1F1E] text-[12.5px] cursor-pointer hover:bg-[#FAFAF8]"
                            @click="handleExport"
                        >
                            Export
                        </button>
                        <button
                            type="button"
                            data-testid="general-import-button"
                            :disabled="importing"
                            class="h-8 px-3 border border-[#DEDCD6] rounded-[8px] bg-white text-[#1F1F1E] text-[12.5px] cursor-pointer hover:bg-[#FAFAF8] disabled:opacity-50"
                            @click="triggerImport"
                        >
                            {{ importing ? 'Importing…' : 'Import' }}
                        </button>
                    </div>
                </div>

                <div class="flex items-center gap-5 py-3.5 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span class="text-[13.5px] font-semibold text-[#1F1F1E]">Reset</span>
                        <span class="text-[12.5px] text-[#6B6A66]">
                            Put general settings back to their defaults.
                        </span>
                    </span>
                    <div class="shrink-0 flex items-center gap-2">
                        <template v-if="confirmingReset">
                            <span class="text-[12px] text-[#8A4A0A]">Reset general settings?</span>
                            <button
                                type="button"
                                data-testid="general-reset-cancel"
                                class="h-8 px-2.5 border border-[#DEDCD6] rounded-[8px] bg-white text-[#3D3C39] text-[12.5px] cursor-pointer"
                                @click="confirmingReset = false"
                            >
                                Cancel
                            </button>
                            <button
                                type="button"
                                data-testid="general-reset-confirm"
                                :disabled="resetting"
                                class="h-8 px-3 border-0 rounded-[8px] bg-[#B42318] text-white text-[12.5px] font-semibold cursor-pointer disabled:opacity-50"
                                @click="handleConfirmReset"
                            >
                                {{ resetting ? 'Resetting…' : 'Confirm reset' }}
                            </button>
                        </template>
                        <button
                            v-else
                            type="button"
                            data-testid="general-reset-button"
                            class="h-8 px-3 border border-[#F1C4BE] rounded-[8px] bg-white text-[#B42318] text-[12.5px] cursor-pointer hover:bg-[#FEF3F2]"
                            @click="confirmingReset = true"
                        >
                            Reset to defaults
                        </button>
                    </div>
                </div>

                <p
                    v-if="dataNotice"
                    data-testid="general-data-notice"
                    class="m-0 pt-2.5 text-[12.5px] text-[#1E6B29]"
                >
                    {{ dataNotice }}
                </p>
                <p
                    v-if="dataError"
                    data-testid="general-data-error"
                    class="m-0 pt-2.5 text-[12.5px] text-[#B42318]"
                >
                    {{ dataError }}
                </p>
            </section>

            <section class="flex flex-col">
                <h3 class="m-0 mb-1 text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                    ABOUT
                </h3>

                <div class="flex items-center gap-5 py-3.5 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span class="text-[13.5px] font-semibold text-[#1F1F1E]">
                            Keera {{ settings.app_version }}
                        </span>
                        <span class="text-[12.5px] text-[#6B6A66]">
                            Running in local web mode.
                        </span>
                    </span>
                </div>
            </section>
        </div>
    </div>
</template>
