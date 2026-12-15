<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
    DEFAULT_TERMINAL_SETTINGS,
    type DefaultShellOption,
    type ExternalTerminalOption,
    type TerminalProfile,
    type TerminalSettings,
    useTerminalSettings,
} from '@/queries/terminalSettingsQuery'
import {
    type SettingsFormSaveState,
    useSettingsFormStore,
} from '@/stores/settingsFormStore'
import type { Project } from '@/types/type'
import type { SettingsSectionDefinition } from './registry'

defineProps<{
    scope: 'global' | 'project'
    project: Project | null
    section: SettingsSectionDefinition
}>()

const SHELL_OPTIONS: { key: DefaultShellOption; label: string }[] = [
    { key: 'zsh', label: 'zsh' },
    { key: 'bash', label: 'bash' },
    { key: 'fish', label: 'fish' },
    { key: 'custom', label: 'Custom…' },
]

const EXTERNAL_TERMINALS: { key: ExternalTerminalOption; label: string }[] = [
    { key: 'terminal', label: 'Terminal' },
    { key: 'iterm', label: 'iTerm' },
    { key: 'warp', label: 'Warp' },
    { key: 'ghostty', label: 'Ghostty' },
]

const BUILTIN_SHELL_IDS = new Set<string>(['zsh', 'bash', 'fish'])

const { settings, isLoading, update } = useTerminalSettings()
const formStore = useSettingsFormStore()

function cloneSettings(source: TerminalSettings): TerminalSettings {
    return {
        default_shell: source.default_shell,
        custom_shell_path: source.custom_shell_path,
        custom_shell_args: [...source.custom_shell_args],
        track_commands: source.track_commands,
        default_profile: source.default_profile,
        profiles: source.profiles.map(profile => ({
            ...profile,
            args: [...profile.args],
        })),
        external_terminal: source.external_terminal,
        env: source.env.map(entry => ({ ...entry })),
    }
}

function parseArgsText(raw: string): string[] {
    const trimmed = raw.trim()
    if (!trimmed) return []
    return trimmed.split(/\s+/).filter(Boolean)
}

function formatArgsText(args: string[]): string {
    return args.join(' ')
}

function formatProfileCommand(profile: TerminalProfile): string {
    return [profile.command, ...profile.args].filter(Boolean).join(' ')
}

function slugifyProfileId(name: string, existingIds: Set<string>): string {
    const base = name
        .toLowerCase()
        .replace(/[^a-z0-9_-]+/g, '-')
        .replace(/^-+|-+$/g, '')
        .slice(0, 40) || 'profile'
    let candidate = base
    let counter = 2
    while (existingIds.has(candidate)) {
        candidate = `${base}-${counter}`
        counter += 1
    }
    return candidate
}

const serverSnapshot = ref<TerminalSettings>(cloneSettings(DEFAULT_TERMINAL_SETTINGS))
const draft = ref<TerminalSettings>(cloneSettings(DEFAULT_TERMINAL_SETTINGS))
const customArgsInput = ref('')
const saveState = ref<SettingsFormSaveState>('idle')
const errorMessage = ref('')

const openMenuProfileId = ref<string | null>(null)
const editingProfileId = ref<string | null>(null)
const editName = ref('')
const editGlyph = ref('')
const editCommand = ref('')
const editArgs = ref('')
const editError = ref('')

const addingProfile = ref(false)
const newProfileName = ref('')
const newProfileGlyph = ref('$')
const newProfileCommand = ref('')
const newProfileArgs = ref('')
const addProfileError = ref('')

function hydrateFromServer(source: TerminalSettings) {
    serverSnapshot.value = cloneSettings(source)
    draft.value = cloneSettings(source)
    customArgsInput.value = formatArgsText(source.custom_shell_args)
    errorMessage.value = ''
    saveState.value = 'idle'
    openMenuProfileId.value = null
    editingProfileId.value = null
    addingProfile.value = false
    addProfileError.value = ''
    editError.value = ''
}

const serializedDraft = computed(() =>
    JSON.stringify({
        ...draft.value,
        custom_shell_args: parseArgsText(customArgsInput.value),
    }),
)
const serializedServer = computed(() => JSON.stringify(serverSnapshot.value))
const isDirty = computed(() => serializedDraft.value !== serializedServer.value)

watch(
    settings,
    loaded => {
        if (!loaded) return
        if (!isDirty.value) {
            hydrateFromServer(loaded)
        } else {
            serverSnapshot.value = cloneSettings(loaded)
        }
    },
    { immediate: true },
)

function selectShell(shell: DefaultShellOption) {
    draft.value.default_shell = shell
    if (shell !== 'custom' && draft.value.profiles.some(profile => profile.id === shell)) {
        draft.value.default_profile = shell
    }
}

function toggleTrackCommands() {
    draft.value.track_commands = !draft.value.track_commands
}

function makeDefaultProfile(profile: TerminalProfile) {
    draft.value.default_profile = profile.id
    if (BUILTIN_SHELL_IDS.has(profile.id)) {
        draft.value.default_shell = profile.id as DefaultShellOption
    }
    openMenuProfileId.value = null
}

function toggleProfileMenu(profileId: string) {
    openMenuProfileId.value = openMenuProfileId.value === profileId ? null : profileId
}

function startEditProfile(profile: TerminalProfile) {
    openMenuProfileId.value = null
    addingProfile.value = false
    editingProfileId.value = profile.id
    editName.value = profile.name
    editGlyph.value = profile.glyph
    editCommand.value = profile.command
    editArgs.value = formatArgsText(profile.args)
    editError.value = ''
}

function cancelEditProfile() {
    editingProfileId.value = null
    editError.value = ''
}

function commitEditProfile(profileId: string) {
    const name = editName.value.trim()
    const glyph = editGlyph.value.trim()
    const command = editCommand.value.trim()
    if (!name || !glyph || !command) {
        editError.value = 'Name, glyph, and command are required.'
        return
    }
    draft.value.profiles = draft.value.profiles.map(profile =>
        profile.id === profileId
            ? {
                  ...profile,
                  name,
                  glyph,
                  command,
                  args: parseArgsText(editArgs.value),
              }
            : profile,
    )
    editingProfileId.value = null
    editError.value = ''
}

function deleteProfile(profileId: string) {
    if (draft.value.profiles.length <= 1) return
    openMenuProfileId.value = null
    if (editingProfileId.value === profileId) {
        editingProfileId.value = null
    }
    draft.value.profiles = draft.value.profiles.filter(profile => profile.id !== profileId)
    if (draft.value.default_profile === profileId) {
        draft.value.default_profile = draft.value.profiles[0].id
    }
}

function openAddProfileForm() {
    openMenuProfileId.value = null
    editingProfileId.value = null
    addingProfile.value = true
    newProfileName.value = ''
    newProfileGlyph.value = '$'
    newProfileCommand.value = ''
    newProfileArgs.value = ''
    addProfileError.value = ''
}

function cancelAddProfile() {
    addingProfile.value = false
    addProfileError.value = ''
}

function commitAddProfile() {
    const name = newProfileName.value.trim()
    const glyph = newProfileGlyph.value.trim() || '$'
    const command = newProfileCommand.value.trim()
    if (!name || !command) {
        addProfileError.value = 'Name and command are required.'
        return
    }
    const existingIds = new Set(draft.value.profiles.map(profile => profile.id))
    const id = slugifyProfileId(name, existingIds)
    draft.value.profiles = [
        ...draft.value.profiles,
        {
            id,
            name,
            glyph: glyph.slice(0, 4),
            command,
            args: parseArgsText(newProfileArgs.value),
        },
    ]
    addingProfile.value = false
    addProfileError.value = ''
}

function selectExternalTerminal(terminal: ExternalTerminalOption) {
    draft.value.external_terminal = terminal
}

function addEnvVar() {
    draft.value.env = [...draft.value.env, { key: '', value: '' }]
}

function removeEnvVar(index: number) {
    draft.value.env = draft.value.env.filter((_, idx) => idx !== index)
}

async function saveChanges() {
    saveState.value = 'saving'
    errorMessage.value = ''
    const payload: TerminalSettings = {
        ...cloneSettings(draft.value),
        custom_shell_args: parseArgsText(customArgsInput.value),
    }
    try {
        const saved = await update.mutateAsync(payload)
        hydrateFromServer(saved)
        saveState.value = 'saved'
    } catch (err) {
        saveState.value = 'error'
        errorMessage.value = err instanceof Error ? err.message : 'Failed to save terminal settings'
        throw err
    }
}

function discardChanges() {
    hydrateFromServer(serverSnapshot.value)
}

let unregister: (() => void) | null = null

onMounted(() => {
    unregister = formStore.register({
        id: 'terminal',
        dirty: () => isDirty.value,
        saveState: () => saveState.value,
        error: () => errorMessage.value,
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
        data-testid="settings-terminal-section"
        class="flex-1 min-w-0 overflow-auto px-9 pt-[26px] pb-[30px]"
    >
        <div class="max-w-[760px] flex flex-col gap-[30px]">
            <div class="flex flex-col gap-1">
                <h2 class="m-0 text-[20px] font-bold tracking-[-0.01em] text-[#1F1F1E]">
                    Terminal
                </h2>
                <p class="m-0 text-[13px] text-[#6B6A66]">
                    The shell agents and the Terminal tab use, and which app opens when you pop a worktree out.
                </p>
            </div>

            <div
                v-if="errorMessage"
                role="alert"
                data-testid="terminal-settings-error"
                class="rounded-[10px] border border-[#F3C6C3] bg-[#FEF3F2] px-3.5 py-2.5 text-[12.5px] text-[#B42318]"
            >
                {{ errorMessage }}
            </div>

            <div
                v-if="isLoading && !settings"
                data-testid="terminal-settings-loading"
                class="text-[13px] text-[#6B6A66]"
            >
                Loading terminal settings…
            </div>

            <template v-else>
                <section class="flex flex-col">
                    <h3 class="m-0 mb-1 text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                        SHELL
                    </h3>

                    <div class="flex items-center gap-5 py-3.5 border-b border-[#F0EEEA]">
                        <span class="flex-1 flex flex-col gap-[3px]">
                            <span class="text-[13.5px] font-semibold text-[#1F1F1E]">Default shell</span>
                            <span class="text-[12.5px] text-[#6B6A66]">
                                Opens when you press + in the Terminal tab, and runs agent commands.
                            </span>
                        </span>
                        <div
                            role="radiogroup"
                            aria-label="Default shell"
                            class="flex gap-0.5 p-[3px] rounded-[9px] bg-[#F2F1EE]"
                        >
                            <button
                                v-for="option in SHELL_OPTIONS"
                                :key="option.key"
                                type="button"
                                role="radio"
                                :aria-checked="draft.default_shell === option.key"
                                :data-testid="`terminal-shell-${option.key}`"
                                :class="[
                                    'h-[28px] px-2.5 border-0 rounded-[7px] text-[12.5px] cursor-pointer transition-colors',
                                    draft.default_shell === option.key
                                        ? 'bg-white text-[#1F1F1E] font-semibold shadow-[0_1px_2px_rgba(20,20,19,0.08)]'
                                        : 'bg-transparent text-[#5F5E5A] hover:text-[#1F1F1E]',
                                ]"
                                @click="selectShell(option.key)"
                            >
                                {{ option.label }}
                            </button>
                        </div>
                    </div>

                    <div
                        v-if="draft.default_shell === 'custom'"
                        data-testid="terminal-custom-shell-fields"
                        class="flex gap-2.5 py-3 border-b border-[#F0EEEA]"
                    >
                        <label class="flex-[2] flex flex-col gap-1.5 text-[12px] font-semibold text-[#6B6A66]">
                            PATH
                            <input
                                v-model="draft.custom_shell_path"
                                type="text"
                                data-testid="terminal-custom-shell-path"
                                placeholder="/opt/homebrew/bin/nu"
                                class="h-[34px] box-border px-2.5 border border-[#DEDCD6] rounded-[8px] font-mono text-[12.5px] font-normal text-[#1F1F1E] bg-white focus:outline-none focus:border-[#1F1F1E]"
                            />
                        </label>
                        <label class="flex-1 flex flex-col gap-1.5 text-[12px] font-semibold text-[#6B6A66]">
                            ARGUMENTS
                            <input
                                v-model="customArgsInput"
                                type="text"
                                data-testid="terminal-custom-shell-args"
                                placeholder="--login"
                                class="h-[34px] box-border px-2.5 border border-[#DEDCD6] rounded-[8px] font-mono text-[12.5px] font-normal text-[#1F1F1E] bg-white focus:outline-none focus:border-[#1F1F1E]"
                            />
                        </label>
                    </div>

                    <div class="flex items-center gap-5 py-3.5 border-b border-[#F0EEEA]">
                        <span class="flex-1 flex flex-col gap-[3px]">
                            <span class="text-[13.5px] font-semibold text-[#1F1F1E]">Track commands</span>
                            <span class="text-[12.5px] text-[#6B6A66]">
                                Shows ✓ / ✕ and how long each command took. Adds a small hook to your shell.
                            </span>
                        </span>
                        <button
                            type="button"
                            role="switch"
                            :aria-checked="draft.track_commands"
                            aria-label="Track commands"
                            data-testid="terminal-track-commands"
                            :class="[
                                'relative inline-flex items-center w-[38px] h-[22px] p-0.5 rounded-full border-0 cursor-pointer transition-colors shrink-0',
                                draft.track_commands ? 'bg-[#1F1F1E]' : 'bg-[#D6D4CE]',
                            ]"
                            @click="toggleTrackCommands"
                        >
                            <span
                                :class="[
                                    'block w-[18px] h-[18px] rounded-full bg-white shadow-sm transition-transform',
                                    draft.track_commands ? 'translate-x-4' : 'translate-x-0',
                                ]"
                            />
                        </button>
                    </div>
                </section>

                <section class="flex flex-col gap-2">
                    <div class="flex items-center">
                        <h3 class="flex-1 m-0 text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                            PROFILES
                        </h3>
                        <span class="text-[12px] text-[#6B6A66]">
                            Pick one from the + ▾ menu in the Terminal tab
                        </span>
                    </div>

                    <div class="flex flex-col border border-[#EEECE7] rounded-xl overflow-visible bg-white">
                        <div
                            v-for="(profile, index) in draft.profiles"
                            :key="profile.id"
                            :data-testid="`terminal-profile-${profile.id}`"
                            :class="[
                                'relative flex flex-col px-3.5 py-3',
                                index > 0 ? 'border-t border-[#F0EEEA]' : '',
                            ]"
                        >
                            <div class="flex items-center gap-3">
                                <span class="shrink-0 w-[30px] h-[30px] rounded-[8px] inline-flex items-center justify-center bg-[#F2F1EE] text-[#3D3C39] font-mono text-[12px] font-semibold">
                                    {{ profile.glyph }}
                                </span>
                                <span class="flex-1 min-w-0 flex flex-col gap-0.5">
                                    <span class="flex items-center gap-2">
                                        <strong class="text-[13.5px] font-semibold text-[#1F1F1E]">
                                            {{ profile.name }}
                                        </strong>
                                        <span
                                            v-if="draft.default_profile === profile.id"
                                            :data-testid="`terminal-profile-default-badge-${profile.id}`"
                                            class="text-[10.5px] font-bold tracking-[0.04em] text-[#6B4700] bg-[#FFF1CC] rounded-[4px] px-1.5 py-px"
                                        >
                                            DEFAULT
                                        </span>
                                    </span>
                                    <span class="font-mono text-[12px] text-[#6B6A66] whitespace-nowrap overflow-hidden text-ellipsis">
                                        {{ formatProfileCommand(profile) }}
                                    </span>
                                </span>

                                <button
                                    v-if="draft.default_profile !== profile.id"
                                    type="button"
                                    :data-testid="`terminal-profile-make-default-${profile.id}`"
                                    class="shrink-0 h-7 px-2.5 border border-[#DEDCD6] rounded-[7px] bg-white text-[#3D3C39] text-[12px] cursor-pointer hover:bg-[#FAFAF8]"
                                    @click="makeDefaultProfile(profile)"
                                >
                                    Make default
                                </button>

                                <div class="relative shrink-0">
                                    <button
                                        type="button"
                                        :aria-label="`More for ${profile.name}`"
                                        :data-testid="`terminal-profile-more-${profile.id}`"
                                        class="w-7 h-7 border-0 rounded-[7px] bg-transparent text-[#9A9893] hover:bg-[#F2F1EE] hover:text-[#1F1F1E] cursor-pointer"
                                        @click="toggleProfileMenu(profile.id)"
                                    >
                                        ⋯
                                    </button>
                                    <div
                                        v-if="openMenuProfileId === profile.id"
                                        class="absolute right-0 top-8 z-20 min-w-[120px] rounded-[8px] border border-[#E2E0DA] bg-white shadow-lg py-1 flex flex-col"
                                    >
                                        <button
                                            type="button"
                                            :data-testid="`terminal-profile-edit-${profile.id}`"
                                            class="px-3 py-1.5 text-left text-[12.5px] text-[#1F1F1E] bg-transparent border-0 hover:bg-[#F5F4F0] cursor-pointer"
                                            @click="startEditProfile(profile)"
                                        >
                                            Edit
                                        </button>
                                        <button
                                            type="button"
                                            :disabled="draft.profiles.length <= 1"
                                            :data-testid="`terminal-profile-delete-${profile.id}`"
                                            class="px-3 py-1.5 text-left text-[12.5px] text-[#B42318] bg-transparent border-0 hover:bg-[#FEF3F2] cursor-pointer disabled:opacity-40 disabled:cursor-default"
                                            @click="deleteProfile(profile.id)"
                                        >
                                            Delete
                                        </button>
                                    </div>
                                </div>
                            </div>

                            <div
                                v-if="editingProfileId === profile.id"
                                class="mt-3 pt-3 border-t border-[#F0EEEA] flex flex-col gap-2.5"
                            >
                                <div class="flex gap-2">
                                    <input
                                        v-model="editName"
                                        type="text"
                                        placeholder="Profile name"
                                        class="flex-[2] h-[34px] box-border px-2.5 border border-[#DEDCD6] rounded-[8px] text-[12.5px] text-[#1F1F1E]"
                                    />
                                    <input
                                        v-model="editGlyph"
                                        type="text"
                                        maxlength="4"
                                        placeholder="$"
                                        class="w-16 h-[34px] box-border px-2.5 border border-[#DEDCD6] rounded-[8px] font-mono text-[12.5px] text-[#1F1F1E]"
                                    />
                                </div>
                                <div class="flex gap-2">
                                    <input
                                        v-model="editCommand"
                                        type="text"
                                        placeholder="/bin/zsh"
                                        class="flex-[2] h-[34px] box-border px-2.5 border border-[#DEDCD6] rounded-[8px] font-mono text-[12.5px] text-[#1F1F1E]"
                                    />
                                    <input
                                        v-model="editArgs"
                                        type="text"
                                        placeholder="-l"
                                        class="flex-1 h-[34px] box-border px-2.5 border border-[#DEDCD6] rounded-[8px] font-mono text-[12.5px] text-[#1F1F1E]"
                                    />
                                </div>
                                <p v-if="editError" class="m-0 text-[12px] text-[#B42318]">
                                    {{ editError }}
                                </p>
                                <div class="flex gap-2 justify-end">
                                    <button
                                        type="button"
                                        class="h-7 px-2.5 border border-[#DEDCD6] rounded-[7px] bg-white text-[#3D3C39] text-[12px] cursor-pointer"
                                        @click="cancelEditProfile"
                                    >
                                        Cancel
                                    </button>
                                    <button
                                        type="button"
                                        class="h-7 px-3 border-0 rounded-[7px] bg-[#1F1F1E] text-white text-[12px] font-semibold cursor-pointer"
                                        @click="commitEditProfile(profile.id)"
                                    >
                                        Apply
                                    </button>
                                </div>
                            </div>
                        </div>
                    </div>

                    <div
                        v-if="addingProfile"
                        data-testid="terminal-add-profile-form"
                        class="flex flex-col gap-2.5 p-3.5 border border-[#E2E0DA] rounded-xl bg-[#FAFAF8]"
                    >
                        <div class="flex gap-2">
                            <input
                                v-model="newProfileName"
                                type="text"
                                data-testid="terminal-new-profile-name"
                                placeholder="Profile name (e.g. Nushell)"
                                class="flex-[2] h-[34px] box-border px-2.5 border border-[#DEDCD6] rounded-[8px] bg-white text-[12.5px] text-[#1F1F1E]"
                            />
                            <input
                                v-model="newProfileGlyph"
                                type="text"
                                maxlength="4"
                                data-testid="terminal-new-profile-glyph"
                                placeholder="$"
                                class="w-16 h-[34px] box-border px-2.5 border border-[#DEDCD6] rounded-[8px] bg-white font-mono text-[12.5px] text-[#1F1F1E]"
                            />
                        </div>
                        <div class="flex gap-2">
                            <input
                                v-model="newProfileCommand"
                                type="text"
                                data-testid="terminal-new-profile-command"
                                placeholder="Command (e.g. /opt/homebrew/bin/nu)"
                                class="flex-[2] h-[34px] box-border px-2.5 border border-[#DEDCD6] rounded-[8px] bg-white font-mono text-[12.5px] text-[#1F1F1E]"
                            />
                            <input
                                v-model="newProfileArgs"
                                type="text"
                                data-testid="terminal-new-profile-args"
                                placeholder="Args (e.g. --login)"
                                class="flex-1 h-[34px] box-border px-2.5 border border-[#DEDCD6] rounded-[8px] bg-white font-mono text-[12.5px] text-[#1F1F1E]"
                            />
                        </div>
                        <p v-if="addProfileError" class="m-0 text-[12px] text-[#B42318]">
                            {{ addProfileError }}
                        </p>
                        <div class="flex gap-2 justify-end">
                            <button
                                type="button"
                                class="h-7 px-2.5 border border-[#DEDCD6] rounded-[7px] bg-white text-[#3D3C39] text-[12px] cursor-pointer"
                                @click="cancelAddProfile"
                            >
                                Cancel
                            </button>
                            <button
                                type="button"
                                data-testid="terminal-new-profile-submit"
                                class="h-7 px-3 border-0 rounded-[7px] bg-[#1F1F1E] text-white text-[12px] font-semibold cursor-pointer"
                                @click="commitAddProfile"
                            >
                                Add profile
                            </button>
                        </div>
                    </div>

                    <button
                        v-else
                        type="button"
                        data-testid="terminal-add-profile-button"
                        class="self-start p-0 border-0 bg-transparent text-[#5F5E5A] hover:text-[#1F1F1E] text-[13px] cursor-pointer"
                        @click="openAddProfileForm"
                    >
                        + Add profile
                    </button>
                </section>

                <section class="flex flex-col">
                    <h3 class="m-0 mb-1 text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                        EXTERNAL TERMINAL
                    </h3>
                    <div class="flex items-center gap-5 py-3.5 border-b border-[#F0EEEA]">
                        <span class="flex-1 flex flex-col gap-[3px]">
                            <span class="text-[13.5px] font-semibold text-[#1F1F1E]">Open worktrees in</span>
                            <span class="text-[12.5px] text-[#6B6A66]">
                                Used by “Open in external terminal” on a worktree or agent.
                            </span>
                        </span>
                        <div
                            role="radiogroup"
                            aria-label="External terminal app"
                            class="flex gap-0.5 p-[3px] rounded-[9px] bg-[#F2F1EE]"
                        >
                            <button
                                v-for="option in EXTERNAL_TERMINALS"
                                :key="option.key"
                                type="button"
                                role="radio"
                                :aria-checked="draft.external_terminal === option.key"
                                :data-testid="`terminal-external-${option.key}`"
                                :class="[
                                    'h-[28px] px-2.5 border-0 rounded-[7px] text-[12.5px] cursor-pointer transition-colors',
                                    draft.external_terminal === option.key
                                        ? 'bg-white text-[#1F1F1E] font-semibold shadow-[0_1px_2px_rgba(20,20,19,0.08)]'
                                        : 'bg-transparent text-[#5F5E5A] hover:text-[#1F1F1E]',
                                ]"
                                @click="selectExternalTerminal(option.key)"
                            >
                                {{ option.label }}
                            </button>
                        </div>
                    </div>
                </section>

                <section class="flex flex-col gap-2">
                    <div class="flex items-center">
                        <h3 class="flex-1 m-0 text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                            ENVIRONMENT
                        </h3>
                        <span class="text-[12px] text-[#6B6A66]">Added to every agent shell</span>
                    </div>

                    <div
                        v-for="(entry, index) in draft.env"
                        :key="index"
                        :data-testid="`terminal-env-row-${index}`"
                        class="flex gap-2"
                    >
                        <input
                            v-model="entry.key"
                            type="text"
                            placeholder="VARIABLE_NAME"
                            :data-testid="`terminal-env-key-${index}`"
                            class="shrink-0 w-[160px] h-[34px] box-border px-2.5 border border-[#E2E0DA] rounded-[8px] font-mono text-[12.5px] text-[#1F1F1E] bg-white focus:outline-none focus:border-[#1F1F1E]"
                        />
                        <input
                            v-model="entry.value"
                            type="text"
                            placeholder="value"
                            :data-testid="`terminal-env-value-${index}`"
                            class="flex-1 min-w-0 h-[34px] box-border px-2.5 border border-[#E2E0DA] rounded-[8px] font-mono text-[12.5px] text-[#3D3C39] bg-white focus:outline-none focus:border-[#1F1F1E]"
                        />
                        <button
                            type="button"
                            :aria-label="`Remove ${entry.key || `variable ${index + 1}`}`"
                            :data-testid="`terminal-env-remove-${index}`"
                            class="shrink-0 w-[34px] h-[34px] border-0 rounded-[8px] bg-transparent text-[#9A9893] hover:bg-[#F2F1EE] hover:text-[#1F1F1E] cursor-pointer"
                            @click="removeEnvVar(index)"
                        >
                            ✕
                        </button>
                    </div>

                    <button
                        type="button"
                        data-testid="terminal-add-env-button"
                        class="self-start p-0 border-0 bg-transparent text-[#5F5E5A] hover:text-[#1F1F1E] text-[13px] cursor-pointer"
                        @click="addEnvVar"
                    >
                        + Add variable
                    </button>
                </section>
            </template>
        </div>
    </div>
</template>
