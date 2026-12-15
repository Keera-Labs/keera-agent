<script setup lang="ts">
import { useHttp } from '@inertiajs/vue3'
import { useQuery, useQueryCache } from '@pinia/colada'
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useGeneralSettings } from '@/queries/generalSettingsQuery'
import { PROJECTS_QUERY_KEY } from '@/queries/projectsQuery'
import { SETTINGS_SUMMARY_QUERY_KEY } from '@/queries/settingsSummaryQuery'
import useWorkspaces, { WORKSPACES_QUERY_KEY } from '@/queries/workspacesQuery'
import { worktreeFilesKey } from '@/queries/worktreeFilesQuery'
import { type SettingsFormSaveState, useSettingsFormStore } from '@/stores/settingsFormStore'
import type { Project } from '@/types/type'
import { PROJECT_COLORS, projectTileColors } from './projectTile'
import type { SettingsScope, SettingsSectionDefinition } from './registry'

const DEFAULT_WORKTREES_DIR = '.claude/worktrees'

const props = defineProps<{
    scope: SettingsScope
    project: Project | null
    section: SettingsSectionDefinition
}>()

interface ProjectPatchPayload {
    name?: string
    workspace_id?: number | null
    color?: string | null
    path?: string
    base_branch?: string | null
    worktrees_dir?: string | null
}

interface WorktreeFilesResponse {
    data: {
        paths: string[]
    }
}

interface CreateWorkspaceResponse {
    data: {
        id: string | number
        attributes: {
            name: string
        }
    }
}

const queryCache = useQueryCache()
const formStore = useSettingsFormStore()
const { settings: globalSettings } = useGeneralSettings()
const { workspaces } = useWorkspaces()

const worktreeGetHttp = useHttp<Record<string, never>, WorktreeFilesResponse>()

const projectId = computed(() => props.project?.id ?? 0)

const worktreeFilesQuery = useQuery({
    key: () => worktreeFilesKey(projectId.value),
    query: async () => {
        if (!projectId.value) return []
        const response = await worktreeGetHttp.get(`/api/projects/${projectId.value}/worktree-files`)
        return response?.data?.paths ?? []
    },
    enabled: () => projectId.value > 0,
})

const serverCopyPaths = computed<string[]>(
    () => worktreeFilesQuery.data.value ?? props.project?.worktree_copy_paths ?? [],
)

const globalBaseBranch = computed(() => globalSettings.value.default_base_branch || 'main')

function defaultColorFor(project: Project | null): string {
    if (!project) return PROJECT_COLORS[0]
    return project.color ?? projectTileColors(project.slug).bg
}

const draft = reactive({
    name: props.project?.name ?? '',
    workspace_id: props.project?.workspace_id ?? null as number | null,
    color: defaultColorFor(props.project),
    colorTouched: false,
    path: props.project?.path ?? '',
    base_branch: props.project?.base_branch ?? null as string | null,
    worktrees_dir: props.project?.worktrees_dir ?? DEFAULT_WORKTREES_DIR,
    copy_paths: [...serverCopyPaths.value],
})

const newCopyPath = ref('')
const creatingWorkspace = ref(false)
const newWorkspaceName = ref('')
const workspaceError = ref('')
const creatingWorkspacePending = ref(false)
const saveState = ref<SettingsFormSaveState>('idle')
const saveError = ref('')

function syncProject(project: Project | null) {
    if (!project) return
    draft.name = project.name
    draft.workspace_id = project.workspace_id ?? null
    draft.color = defaultColorFor(project)
    draft.colorTouched = false
    draft.path = project.path
    draft.base_branch = project.base_branch ?? null
    draft.worktrees_dir = project.worktrees_dir ?? DEFAULT_WORKTREES_DIR
}

function syncCopyPaths(paths: string[]) {
    draft.copy_paths = [...paths]
}

function draftMatchesProject(project: Project | null): boolean {
    if (!project) return true
    const serverWorktreesDir = project.worktrees_dir ?? DEFAULT_WORKTREES_DIR
    const serverBaseBranch = project.base_branch ?? null
    const serverColor = defaultColorFor(project)
    return (
        draft.name.trim() === project.name &&
        draft.workspace_id === (project.workspace_id ?? null) &&
        (!draft.colorTouched || draft.color.toLowerCase() === serverColor.toLowerCase()) &&
        draft.path.trim() === project.path &&
        draft.base_branch === serverBaseBranch &&
        (draft.worktrees_dir.trim() || DEFAULT_WORKTREES_DIR) === serverWorktreesDir
    )
}

function draftMatchesCopyPaths(paths: string[]): boolean {
    if (draft.copy_paths.length !== paths.length) return false
    return draft.copy_paths.every((item, index) => item === paths[index])
}

const projectFieldsDirty = computed(() => !draftMatchesProject(props.project))

const copyPathsDirty = computed(() => !draftMatchesCopyPaths(serverCopyPaths.value))

const isDirty = computed(() => projectFieldsDirty.value || copyPathsDirty.value)

watch(
    () => props.project,
    (next, prev) => {
        if (!next) return
        const switchedProject = !prev || next.id !== prev.id
        if (switchedProject || draftMatchesProject(prev)) {
            syncProject(next)
        }
        if (switchedProject) {
            syncCopyPaths(serverCopyPaths.value)
        }
    },
    { deep: true },
)

watch(
    serverCopyPaths,
    (next, prev) => {
        if (!prev || draftMatchesCopyPaths(prev)) {
            syncCopyPaths(next)
        }
    },
    { deep: true },
)

const effectiveBaseBranch = computed(() => draft.base_branch ?? globalBaseBranch.value)
const isBaseBranchCustom = computed(() => draft.base_branch !== null)

const isCustomColor = computed(
    () => !PROJECT_COLORS.some(hex => hex.toLowerCase() === draft.color.toLowerCase()),
)

const workspaceSelectValue = computed(() => {
    if (creatingWorkspace.value) return '__new'
    return draft.workspace_id === null ? '' : String(draft.workspace_id)
})

function onWorkspaceChange(event: Event) {
    const value = (event.target as HTMLSelectElement).value
    if (value === '__new') {
        creatingWorkspace.value = true
        workspaceError.value = ''
        return
    }
    creatingWorkspace.value = false
    draft.workspace_id = value ? Number(value) : null
}

async function createWorkspace() {
    const trimmed = newWorkspaceName.value.trim()
    if (!trimmed) {
        workspaceError.value = 'Workspace name is required.'
        return
    }
    creatingWorkspacePending.value = true
    workspaceError.value = ''
    try {
        const createHttp = useHttp<{ name: string }, CreateWorkspaceResponse>({ name: trimmed })
        const response = await createHttp.post('/api/workspaces')
        const createdId = response?.data?.id !== undefined ? Number(response.data.id) : null
        await queryCache.invalidateQueries({ key: WORKSPACES_QUERY_KEY })
        if (createdId !== null && !Number.isNaN(createdId)) {
            draft.workspace_id = createdId
        }
        newWorkspaceName.value = ''
        creatingWorkspace.value = false
    } catch (err) {
        workspaceError.value = err instanceof Error ? err.message : 'Could not create workspace.'
    } finally {
        creatingWorkspacePending.value = false
    }
}

function cancelCreateWorkspace() {
    creatingWorkspace.value = false
    newWorkspaceName.value = ''
    workspaceError.value = ''
}

function selectColor(hex: string) {
    draft.color = hex
    draft.colorTouched = true
}

function onCustomColorInput(event: Event) {
    const value = (event.target as HTMLInputElement).value
    if (value) {
        draft.color = value
        draft.colorTouched = true
    }
}

function onBaseBranchInput(event: Event) {
    const value = (event.target as HTMLInputElement).value
    draft.base_branch = value
}

function resetBaseBranch() {
    draft.base_branch = null
}

function addCopyPath() {
    const cleaned = newCopyPath.value.trim()
    if (!cleaned) return
    if (!draft.copy_paths.includes(cleaned)) {
        draft.copy_paths = [...draft.copy_paths, cleaned]
    }
    newCopyPath.value = ''
}

function removeCopyPath(pathToRemove: string) {
    draft.copy_paths = draft.copy_paths.filter(item => item !== pathToRemove)
}

async function saveChanges() {
    if (!props.project) return
    saveState.value = 'saving'
    saveError.value = ''
    try {
        if (projectFieldsDirty.value) {
            const trimmedPath = draft.path.trim()
            const payload: ProjectPatchPayload = {
                name: draft.name.trim(),
                workspace_id: draft.workspace_id,
                color: draft.colorTouched ? draft.color : props.project.color ?? null,
                base_branch: draft.base_branch === null ? null : draft.base_branch.trim() || null,
                worktrees_dir: draft.worktrees_dir.trim() || DEFAULT_WORKTREES_DIR,
            }
            if (trimmedPath !== props.project.path) {
                payload.path = trimmedPath
            }
            const patchHttp = useHttp<ProjectPatchPayload, Project>(payload)
            const updated = await patchHttp.patch(`/api/projects/${props.project.id}`)
            if (updated) {
                syncProject(updated)
            }
            await Promise.all([
                queryCache.invalidateQueries({ key: PROJECTS_QUERY_KEY }),
                queryCache.invalidateQueries({ key: ['projects', 'all'] }),
                queryCache.invalidateQueries({ key: SETTINGS_SUMMARY_QUERY_KEY }),
            ])
        }

        if (copyPathsDirty.value) {
            const putHttp = useHttp<{ paths: string[] }, WorktreeFilesResponse>({
                paths: [...draft.copy_paths],
            })
            const updatedFiles = await putHttp.put(
                `/api/projects/${props.project.id}/worktree-files`,
            )
            const savedPaths = updatedFiles?.data?.paths ?? [...draft.copy_paths]
            queryCache.setQueryData(worktreeFilesKey(props.project.id), savedPaths)
            syncCopyPaths(savedPaths)
        }

        saveState.value = 'saved'
    } catch (err) {
        saveState.value = 'error'
        saveError.value = err instanceof Error ? err.message : 'Failed to save project settings'
        throw err
    }
}

function discardChanges() {
    saveError.value = ''
    saveState.value = 'idle'
    creatingWorkspace.value = false
    newWorkspaceName.value = ''
    workspaceError.value = ''
    syncProject(props.project)
    syncCopyPaths(serverCopyPaths.value)
}

let unregister: (() => void) | null = null

onMounted(() => {
    unregister = formStore.register({
        id: 'project-general',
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
        data-testid="settings-project-general-section"
        class="flex-1 min-h-0 flex flex-col overflow-hidden"
    >
        <div class="shrink-0 flex flex-col gap-4 px-9 pt-[26px] border-b border-[#EEECE7]">
            <div class="flex items-center gap-3 pb-[18px]">
                <span class="flex-1 min-w-0 flex flex-col gap-1">
                    <h2 class="m-0 text-[20px] font-bold tracking-[-0.01em] text-[#1F1F1E]">
                        General
                    </h2>
                    <span class="text-[13px] text-[#6B6A66]">
                        Name, repository, base branch and worktrees for {{ project?.name ?? 'this project' }}.
                    </span>
                </span>
                <span
                    v-if="isBaseBranchCustom"
                    data-testid="project-general-custom-count"
                    class="text-[12.5px] text-[#8A4A0A]"
                >
                    1 custom
                </span>
            </div>
        </div>

        <div class="flex-1 min-h-0 overflow-y-auto px-9 pt-2 pb-[30px]">
            <div class="max-w-[820px] flex flex-col">
                <div class="flex items-center gap-5 py-4 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <label
                            for="project-general-name"
                            class="text-[13.5px] font-semibold text-[#1F1F1E]"
                        >
                            Name
                        </label>
                        <span class="text-[12.5px] text-[#6B6A66]">
                            Shown in the sidebar, tabs and tasks.
                        </span>
                    </span>
                    <input
                        id="project-general-name"
                        v-model="draft.name"
                        data-testid="project-general-name"
                        type="text"
                        class="shrink-0 w-[240px] h-[34px] px-2.5 border border-[#E2E0DA] rounded-[8px] bg-white text-[13px] text-[#1F1F1E] outline-none focus:border-[#1F1F1E]"
                    >
                    <span class="shrink-0 w-[56px]" />
                    <span class="shrink-0 w-[52px]" />
                </div>

                <div class="flex flex-col border-b border-[#F0EEEA]">
                    <div class="flex items-center gap-5 py-4">
                        <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                            <label
                                for="project-general-workspace"
                                class="text-[13.5px] font-semibold text-[#1F1F1E]"
                            >
                                Workspace
                            </label>
                            <span class="text-[12.5px] text-[#6B6A66]">
                                Which workspace this project belongs to.
                            </span>
                        </span>
                        <span class="shrink-0 relative inline-flex">
                            <select
                                id="project-general-workspace"
                                data-testid="project-general-workspace"
                                :value="workspaceSelectValue"
                                class="appearance-none w-[240px] h-[34px] pl-3 pr-7 border border-[#E2E0DA] rounded-[8px] bg-white text-[13px] text-[#1F1F1E] cursor-pointer outline-none focus:border-[#1F1F1E]"
                                @change="onWorkspaceChange"
                            >
                                <option value="">No workspace</option>
                                <option
                                    v-for="ws in workspaces"
                                    :key="ws.id"
                                    :value="String(ws.id)"
                                >
                                    {{ ws.name }}
                                </option>
                                <option value="__new">New workspace…</option>
                            </select>
                            <span
                                aria-hidden="true"
                                class="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-[11px] text-[#9A9893]"
                            >
                                ▾
                            </span>
                        </span>
                        <span class="shrink-0 w-[56px]" />
                        <span class="shrink-0 w-[52px]" />
                    </div>

                    <div
                        v-if="creatingWorkspace"
                        data-testid="project-general-new-workspace"
                        class="flex items-center gap-2 pb-4"
                    >
                        <input
                            v-model="newWorkspaceName"
                            data-testid="project-general-new-workspace-input"
                            type="text"
                            placeholder="Workspace name"
                            class="flex-1 max-w-[260px] h-[32px] px-2.5 border border-[#DEDCD6] rounded-[8px] text-[13px] text-[#1F1F1E] outline-none focus:border-[#1F1F1E]"
                            @keydown.enter.prevent="createWorkspace"
                        >
                        <button
                            type="button"
                            data-testid="project-general-new-workspace-submit"
                            :disabled="creatingWorkspacePending"
                            class="h-8 px-3 border-0 rounded-[8px] bg-[#1F1F1E] text-white text-[12.5px] font-semibold cursor-pointer disabled:opacity-50"
                            @click="createWorkspace"
                        >
                            {{ creatingWorkspacePending ? 'Creating…' : 'Create' }}
                        </button>
                        <button
                            type="button"
                            data-testid="project-general-new-workspace-cancel"
                            class="h-8 px-2.5 border border-[#DEDCD6] rounded-[8px] bg-white text-[#3D3C39] text-[12.5px] cursor-pointer"
                            @click="cancelCreateWorkspace"
                        >
                            Cancel
                        </button>
                        <span v-if="workspaceError" class="text-[12px] text-[#B42318]">
                            {{ workspaceError }}
                        </span>
                    </div>
                </div>

                <div class="flex items-center gap-5 py-4 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span class="text-[13.5px] font-semibold text-[#1F1F1E]">Color</span>
                        <span class="text-[12.5px] text-[#6B6A66]">
                            Used for the project’s tile and tags.
                        </span>
                    </span>
                    <div
                        role="radiogroup"
                        aria-label="Color"
                        class="shrink-0 flex items-center gap-2"
                    >
                        <button
                            v-for="(hex, index) in PROJECT_COLORS"
                            :key="hex"
                            type="button"
                            role="radio"
                            :aria-checked="draft.color.toLowerCase() === hex.toLowerCase()"
                            :aria-label="`Color ${index + 1}`"
                            :data-testid="`project-general-color-${index}`"
                            class="w-6 h-6 rounded-[7px] border-0 cursor-pointer"
                            :style="{
                                backgroundColor: hex,
                                boxShadow:
                                    draft.color.toLowerCase() === hex.toLowerCase()
                                        ? '0 0 0 2px #FFFFFF, 0 0 0 4px #1F1F1E'
                                        : 'none',
                            }"
                            @click="selectColor(hex)"
                        />
                        <span class="w-px h-5 mx-0.5 bg-[#E2E0DA]" />
                        <label
                            title="Custom color"
                            class="relative w-6 h-6 rounded-[7px] overflow-hidden cursor-pointer"
                            :style="
                                isCustomColor
                                    ? {
                                          backgroundColor: draft.color,
                                          boxShadow: '0 0 0 2px #FFFFFF, 0 0 0 4px #1F1F1E',
                                      }
                                    : {
                                          background:
                                              'conic-gradient(#F5BC00, #E8710A, #B42318, #7C3AED, #2F6FB0, #0B6E63, #F5BC00)',
                                          boxShadow: 'inset 0 0 0 1px rgba(0,0,0,0.08)',
                                      }
                            "
                        >
                            <input
                                type="color"
                                aria-label="Custom color"
                                data-testid="project-general-color-custom"
                                :value="draft.color"
                                class="absolute inset-0 w-full h-full opacity-0 cursor-pointer border-0 p-0"
                                @input="onCustomColorInput"
                            >
                        </label>
                        <span
                            v-if="isCustomColor"
                            data-testid="project-general-color-hex"
                            class="font-mono text-[12px] text-[#6B6A66]"
                        >
                            {{ draft.color }}
                        </span>
                    </div>
                    <span class="shrink-0 w-[56px]" />
                    <span class="shrink-0 w-[52px]" />
                </div>

                <div class="flex items-center gap-5 py-4 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <label
                            for="project-general-path"
                            class="text-[13.5px] font-semibold text-[#1F1F1E]"
                        >
                            Repository
                        </label>
                        <span class="text-[12.5px] text-[#6B6A66]">
                            Where this project lives on your machine.
                        </span>
                    </span>
                    <input
                        id="project-general-path"
                        v-model="draft.path"
                        data-testid="project-general-path"
                        type="text"
                        class="shrink-0 w-[240px] h-[34px] px-2.5 border border-[#E2E0DA] rounded-[8px] bg-white font-mono text-[12.5px] text-[#1F1F1E] outline-none focus:border-[#1F1F1E]"
                    >
                    <span class="shrink-0 w-[56px]" />
                    <span class="shrink-0 w-[52px]" />
                </div>

                <div class="flex items-center gap-5 py-4 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <label
                            for="project-general-base-branch"
                            class="text-[13.5px] font-semibold text-[#1F1F1E]"
                        >
                            Base branch
                        </label>
                        <span class="text-[12.5px] text-[#6B6A66]">
                            Agents branch from here and open PRs into it.
                        </span>
                    </span>
                    <input
                        id="project-general-base-branch"
                        :value="effectiveBaseBranch"
                        data-testid="project-general-base-branch"
                        type="text"
                        class="shrink-0 w-[240px] h-[34px] px-2.5 border border-[#E2E0DA] rounded-[8px] bg-white font-mono text-[12.5px] text-[#1F1F1E] outline-none focus:border-[#1F1F1E]"
                        @input="onBaseBranchInput"
                    >
                    <span
                        data-testid="project-general-base-branch-tag"
                        :class="[
                            'shrink-0 w-[56px] text-center text-[11px] py-0.5 px-1.5 rounded-[5px]',
                            isBaseBranchCustom
                                ? 'bg-[#FFF1E3] text-[#8A4A0A] font-semibold'
                                : 'bg-[#F2F1EE] text-[#6B6A66]',
                        ]"
                    >
                        {{ isBaseBranchCustom ? 'Custom' : 'Global' }}
                    </span>
                    <button
                        v-if="isBaseBranchCustom"
                        type="button"
                        data-testid="project-general-base-branch-reset"
                        aria-label="Reset Base branch to global default"
                        class="shrink-0 w-[52px] h-7 p-0 border-0 rounded-[6px] bg-transparent text-[#5F5E5A] text-[12.5px] underline underline-offset-[3px] cursor-pointer"
                        @click="resetBaseBranch"
                    >
                        Reset
                    </button>
                    <span v-else class="shrink-0 w-[52px]" />
                </div>

                <div class="flex items-center gap-5 py-4 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <label
                            for="project-general-worktrees-dir"
                            class="text-[13.5px] font-semibold text-[#1F1F1E]"
                        >
                            Worktrees folder
                        </label>
                        <span class="text-[12.5px] text-[#6B6A66]">
                            Each agent gets its own checkout here.
                        </span>
                    </span>
                    <input
                        id="project-general-worktrees-dir"
                        v-model="draft.worktrees_dir"
                        data-testid="project-general-worktrees-dir"
                        type="text"
                        :placeholder="DEFAULT_WORKTREES_DIR"
                        class="shrink-0 w-[240px] h-[34px] px-2.5 border border-[#E2E0DA] rounded-[8px] bg-white font-mono text-[12.5px] text-[#1F1F1E] outline-none focus:border-[#1F1F1E]"
                    >
                    <span class="shrink-0 w-[56px]" />
                    <span class="shrink-0 w-[52px]" />
                </div>

                <div class="flex flex-col gap-3 py-4 border-b border-[#F0EEEA]">
                    <div class="flex flex-col gap-[3px]">
                        <span class="text-[13.5px] font-semibold text-[#1F1F1E]">
                            Worktree copied files
                        </span>
                        <span class="text-[12.5px] text-[#6B6A66]">
                            Relative paths copied from the repository root into every new agent worktree (e.g. .env).
                        </span>
                    </div>

                    <div
                        v-if="draft.copy_paths.length > 0"
                        data-testid="project-general-copy-paths-list"
                        class="flex flex-wrap gap-1.5"
                    >
                        <span
                            v-for="item in draft.copy_paths"
                            :key="item"
                            class="inline-flex items-center gap-1.5 h-7 pl-2.5 pr-1.5 rounded-[7px] bg-[#F2F1EE] font-mono text-[12px] text-[#1F1F1E]"
                        >
                            <span>{{ item }}</span>
                            <button
                                type="button"
                                :aria-label="`Remove ${item}`"
                                :data-testid="`project-general-remove-copy-path-${item}`"
                                class="w-4 h-4 inline-flex items-center justify-center border-0 rounded bg-transparent text-[#6B6A66] hover:text-[#1F1F1E] cursor-pointer p-0"
                                @click="removeCopyPath(item)"
                            >
                                ×
                            </button>
                        </span>
                    </div>
                    <span v-else class="text-[12px] text-[#9A9893]">
                        No extra files copied into new worktrees.
                    </span>

                    <div class="flex items-center gap-2 max-w-[380px]">
                        <input
                            v-model="newCopyPath"
                            data-testid="project-general-copy-path-input"
                            type="text"
                            placeholder=".env"
                            class="flex-1 h-8 px-2.5 border border-[#E2E0DA] rounded-[8px] bg-white font-mono text-[12.5px] text-[#1F1F1E] outline-none focus:border-[#1F1F1E]"
                            @keydown.enter.prevent="addCopyPath"
                        >
                        <button
                            type="button"
                            data-testid="project-general-copy-path-add"
                            class="h-8 px-3 border border-[#DEDCD6] rounded-[8px] bg-white text-[#1F1F1E] text-[12.5px] cursor-pointer hover:bg-[#FAFAF8]"
                            @click="addCopyPath"
                        >
                            Add
                        </button>
                    </div>
                </div>
            </div>
        </div>
    </div>
</template>
