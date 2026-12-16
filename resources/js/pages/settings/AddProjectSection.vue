<script setup lang="ts">
import { useHttp } from '@inertiajs/vue3'
import { useQueryCache } from '@pinia/colada'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { PROJECTS_QUERY_KEY } from '@/queries/projectsQuery'
import { SETTINGS_SUMMARY_QUERY_KEY } from '@/queries/settingsSummaryQuery'
import type { Project } from '@/types/type'
import { PROJECT_COLORS, projectTileLetter, tileForeground } from './projectTile'

interface ValidatePathResponse {
    exists: boolean
    expanded: string
    is_git: boolean
    has_commits: boolean
    branch: string | null
    remote: string | null
}

interface CreateProjectPayload {
    name: string
    path: string
    language: string
    workspace_id: number | null
    create_dir: boolean
}

interface WorkflowOption {
    id: 'full' | 'quick' | 'direct'
    label: string
    hint: string
}

const WORKFLOW_OPTIONS: WorkflowOption[] = [
    { id: 'full', label: 'Full review', hint: 'Build → Self-review → Peer review → QA → Merge' },
    { id: 'quick', label: 'Quick', hint: 'Build → Self-review → Merge' },
    { id: 'direct', label: 'Direct', hint: 'Build only, no review steps' },
]

const emit = defineEmits<{
    created: [project: Project]
    cancel: []
}>()

const queryCache = useQueryCache()
const validateHttp = useHttp<Record<string, never>, ValidatePathResponse>()
const createHttp = useHttp<CreateProjectPayload, Project>({
    name: '',
    path: '',
    language: 'Other',
    workspace_id: null,
    create_dir: false,
})

const folder = ref('')
const name = ref('')
const nameEdited = ref(false)
const baseBranch = ref('main')
const colorIndex = ref(1)
const workflow = ref<WorkflowOption['id']>('quick')
const validation = ref<ValidatePathResponse | null>(null)
const validating = ref(false)
const submitting = ref(false)
const error = ref('')
const confirmCreateDir = ref<string | null>(null)

let validateTimer: ReturnType<typeof setTimeout> | null = null

const selectedColor = computed(() => PROJECT_COLORS[colorIndex.value] ?? PROJECT_COLORS[0])
const tileLetter = computed(() => projectTileLetter(name.value || folderBasename(folder.value) || 'P'))
const tileStyle = computed(() => ({
    backgroundColor: selectedColor.value,
    color: tileForeground(selectedColor.value),
}))
const workflowHint = computed(
    () => WORKFLOW_OPTIONS.find(option => option.id === workflow.value)?.hint ?? '',
)

function folderBasename(rawPath: string): string {
    const trimmed = rawPath.trim().replace(/\/+$/, '')
    if (!trimmed) return ''
    const parts = trimmed.split('/')
    return parts[parts.length - 1] ?? ''
}

function titleFromFolder(rawPath: string): string {
    const base = folderBasename(rawPath)
    if (!base) return ''
    return base
        .split(/[-_]+/)
        .filter(Boolean)
        .map(part => part[0].toUpperCase() + part.slice(1))
        .join(' ')
}

async function runValidatePath(rawPath: string) {
    const trimmed = rawPath.trim()
    if (!trimmed) {
        validation.value = null
        validating.value = false
        return
    }
    validating.value = true
    try {
        const result = await validateHttp.get(`/api/validate-path?path=${encodeURIComponent(trimmed)}`)
        if (folder.value.trim() !== trimmed) return
        validation.value = result ?? null
        if (result?.branch) {
            baseBranch.value = result.branch
        }
    } catch {
        if (folder.value.trim() === trimmed) {
            validation.value = null
        }
    } finally {
        if (folder.value.trim() === trimmed) {
            validating.value = false
        }
    }
}

watch(folder, value => {
    confirmCreateDir.value = null
    error.value = ''
    if (!nameEdited.value) {
        name.value = titleFromFolder(value)
    }
    if (validateTimer) clearTimeout(validateTimer)
    if (!value.trim()) {
        validation.value = null
        validating.value = false
        return
    }
    validateTimer = setTimeout(() => {
        void runValidatePath(value)
    }, 250)
})

onBeforeUnmount(() => {
    if (validateTimer) clearTimeout(validateTimer)
})

function onNameInput(event: Event) {
    nameEdited.value = true
    name.value = (event.target as HTMLInputElement).value
}

interface ServerErrorPayload {
    error?: string
    expanded?: string
}

function parseErrorObject(source: unknown): ServerErrorPayload | null {
    if (!source) return null
    if (typeof source === 'string') {
        try {
            return parseErrorObject(JSON.parse(source))
        } catch {
            return null
        }
    }
    if (typeof source !== 'object') return null
    const record = source as Record<string, unknown>
    const errorCode = typeof record.error === 'string' && record.error.trim() ? record.error : undefined
    const expandedPath = typeof record.expanded === 'string' && record.expanded.trim() ? record.expanded : undefined
    if (errorCode || expandedPath) {
        return { error: errorCode, expanded: expandedPath }
    }
    if (record.errors && typeof record.errors === 'object') {
        return parseErrorObject(record.errors)
    }
    return null
}

function extractServerError(err: unknown): ServerErrorPayload | null {
    const direct = parseErrorObject(err)
    if (direct) return direct
    if (!err || typeof err !== 'object') return null
    const response = (err as Record<string, unknown>).response as Record<string, unknown> | undefined
    return parseErrorObject(response?.data)
}

function applySubmitError(payload: ServerErrorPayload | null, createDir: boolean, fallbackPath: string) {
    if (payload?.error === 'path_not_found' && !createDir) {
        confirmCreateDir.value = payload.expanded ?? fallbackPath
        error.value = ''
        return
    }
    confirmCreateDir.value = null
    error.value = payload?.error ?? 'Could not add project.'
}

async function submit(createDir = false) {
    const trimmedName = name.value.trim()
    const trimmedPath = folder.value.trim()
    if (!trimmedName || !trimmedPath) {
        error.value = 'Folder and name are required.'
        return
    }

    error.value = ''
    submitting.value = true
    Object.assign(createHttp, {
        name: trimmedName,
        path: trimmedPath,
        language: 'Other',
        workspace_id: null,
        create_dir: createDir,
    })

    try {
        const created = await createHttp.post('/api/projects', {
            onError: errors => {
                applySubmitError(extractServerError(errors), createDir, trimmedPath)
            },
        })
        if (!created) return
        confirmCreateDir.value = null
        queryCache.invalidateQueries({ key: PROJECTS_QUERY_KEY })
        queryCache.invalidateQueries({ key: ['projects', 'all'] })
        queryCache.invalidateQueries({ key: SETTINGS_SUMMARY_QUERY_KEY })
        emit('created', created)
    } catch (err) {
        const payload = extractServerError(err)
        if (payload) {
            applySubmitError(payload, createDir, trimmedPath)
        } else if (!confirmCreateDir.value && !error.value) {
            error.value = err instanceof Error ? err.message : 'Could not add project.'
        }
    } finally {
        submitting.value = false
    }
}
</script>

<template>
    <div
        data-testid="settings-add-project"
        class="flex-1 min-h-0 overflow-y-auto px-9 py-7"
    >
        <form class="max-w-[620px] flex flex-col gap-6" @submit.prevent="submit(false)">
            <div class="flex items-center gap-3.5">
                <span
                    class="shrink-0 w-10 h-10 rounded-[10px] inline-flex items-center justify-center text-[18px] font-extrabold"
                    :style="tileStyle"
                >
                    {{ tileLetter }}
                </span>
                <div class="flex flex-col gap-0.5">
                    <h2 class="m-0 text-[20px] font-bold tracking-[-0.01em] text-[#1F1F1E]">Add a project</h2>
                    <span class="text-[13px] text-[#6B6A66]">
                        Point Keera at a git repository. It reads the repo to fill in the rest.
                    </span>
                </div>
            </div>

            <div class="flex flex-col gap-2">
                <label for="np-folder" class="text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                    FOLDER
                </label>
                <input
                    id="np-folder"
                    v-model="folder"
                    data-testid="add-project-folder"
                    type="text"
                    placeholder="~/code/acme/billing-api"
                    class="w-full h-[38px] px-3 border border-[#DEDCD6] rounded-[8px] font-mono text-[12.5px] text-[#1F1F1E] outline-none focus:border-[#1F1F1E]"
                >

                <div
                    v-if="validating"
                    data-testid="add-project-validating"
                    class="px-3 py-2.5 rounded-[8px] bg-[#FAFAF8] text-[12.5px] text-[#6B6A66]"
                >
                    Checking folder…
                </div>
                <div
                    v-else-if="validation?.exists && validation.is_git"
                    data-testid="add-project-git-found"
                    class="flex items-center gap-2 px-3 py-2.5 rounded-[8px] bg-[#F2F8F3] text-[12.5px] text-[#1E6B29]"
                >
                    <span aria-hidden="true">✓</span>
                    <span>
                        Git repository found
                        <template v-if="validation.remote">
                            · <span class="font-mono">origin {{ validation.remote }}</span>
                        </template>
                        <template v-if="validation.branch">
                            · on <span class="font-mono">{{ validation.branch }}</span>
                        </template>
                    </span>
                    <span v-if="!validation.has_commits" data-testid="add-project-no-commits" class="text-[#6B6A66]">
                        · No commits yet: make an initial commit to enable agent worktrees and diffs.
                    </span>
                </div>
                <div
                    v-else-if="validation?.exists && !validation.is_git"
                    data-testid="add-project-dir-found"
                    class="px-3 py-2.5 rounded-[8px] bg-[#FAFAF8] text-[12.5px] text-[#6B6A66]"
                >
                    Directory found at <span class="font-mono">{{ validation.expanded }}</span> (not a git repository).
                </div>
                <div
                    v-else-if="validation && !validation.exists"
                    data-testid="add-project-dir-missing"
                    class="px-3 py-2.5 rounded-[8px] bg-[#FFF8EB] text-[12.5px] text-[#8A4A0A]"
                >
                    Directory <span class="font-mono">{{ validation.expanded }}</span> does not exist yet.
                </div>
            </div>

            <div class="flex gap-4">
                <div class="flex-1 flex flex-col gap-2">
                    <label for="np-name" class="text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                        NAME
                    </label>
                    <input
                        id="np-name"
                        :value="name"
                        data-testid="add-project-name"
                        type="text"
                        placeholder="Billing API"
                        class="h-[38px] px-3 border border-[#DEDCD6] rounded-[8px] text-[13px] text-[#1F1F1E] outline-none focus:border-[#1F1F1E]"
                        @input="onNameInput"
                    >
                </div>

                <div class="flex-1 flex flex-col gap-2">
                    <label for="np-branch" class="text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                        BASE BRANCH
                    </label>
                    <input
                        id="np-branch"
                        v-model="baseBranch"
                        data-testid="add-project-branch"
                        type="text"
                        class="h-[38px] px-3 border border-[#DEDCD6] rounded-[8px] font-mono text-[12.5px] text-[#1F1F1E] outline-none focus:border-[#1F1F1E]"
                    >
                </div>
            </div>

            <div class="flex flex-col gap-2">
                <span class="text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">COLOR</span>
                <div role="radiogroup" aria-label="Project color" class="flex gap-2.5">
                    <button
                        v-for="(hex, index) in PROJECT_COLORS"
                        :key="hex"
                        type="button"
                        role="radio"
                        :aria-checked="colorIndex === index"
                        :aria-label="`Color ${index + 1}`"
                        class="w-6 h-6 rounded-[7px] border-0 cursor-pointer"
                        :style="{
                            backgroundColor: hex,
                            boxShadow: colorIndex === index ? '0 0 0 2px #FFFFFF, 0 0 0 4px #1F1F1E' : 'none',
                        }"
                        @click="colorIndex = index"
                    />
                </div>
            </div>

            <div class="flex flex-col gap-2">
                <span class="text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">WORKFLOW</span>
                <div class="flex items-center gap-3 flex-wrap">
                    <div role="radiogroup" aria-label="Workflow" class="flex gap-0.5 p-[3px] rounded-[9px] bg-[#F2F1EE]">
                        <button
                            v-for="option in WORKFLOW_OPTIONS"
                            :key="option.id"
                            type="button"
                            role="radio"
                            :aria-checked="workflow === option.id"
                            :class="[
                                'h-[30px] px-3 inline-flex items-center border-0 rounded-[7px] text-[12.5px] cursor-pointer',
                                workflow === option.id
                                    ? 'bg-white text-[#1F1F1E] font-semibold shadow-[0_1px_2px_rgba(20,20,19,0.12)]'
                                    : 'bg-transparent text-[#5F5E5A]',
                            ]"
                            @click="workflow = option.id"
                        >
                            {{ option.label }}
                        </button>
                    </div>
                    <span class="text-[12.5px] text-[#6B6A66]">{{ workflowHint }}</span>
                </div>
            </div>

            <p class="m-0 text-[12.5px] text-[#6B6A66]">
                Everything else — prompts, agents and commands — starts from your global settings. You can change any of it later in this project’s settings.
            </p>

            <div
                v-if="confirmCreateDir"
                data-testid="add-project-confirm-dir"
                class="flex items-center justify-between gap-3 px-3.5 py-3 rounded-[8px] border border-[#E2E0DA] bg-[#FAFAF8] text-[12.5px] text-[#1F1F1E]"
            >
                <span>
                    Directory <span class="font-mono">{{ confirmCreateDir }}</span> does not exist. Create it?
                </span>
                <button
                    type="button"
                    data-testid="add-project-confirm-create"
                    :disabled="submitting"
                    class="shrink-0 h-8 px-3 border-0 rounded-[7px] bg-[#1F1F1E] text-white text-[12.5px] font-semibold cursor-pointer"
                    @click="submit(true)"
                >
                    {{ submitting ? 'Creating…' : 'Create & add' }}
                </button>
            </div>

            <p v-if="error" data-testid="add-project-error" class="m-0 text-[12.5px] text-[#B42318]">
                {{ error }}
            </p>

            <div class="flex gap-2.5">
                <button
                    type="submit"
                    data-testid="add-project-submit"
                    :disabled="submitting"
                    class="h-[38px] px-[18px] border-0 rounded-[8px] bg-[#1F1F1E] text-white text-[13px] font-semibold cursor-pointer hover:opacity-90 disabled:opacity-50"
                >
                    {{ submitting ? 'Adding…' : 'Add project' }}
                </button>
                <button
                    type="button"
                    data-testid="add-project-cancel"
                    class="h-[38px] px-3.5 border border-[#DEDCD6] rounded-[8px] bg-white text-[#3D3C39] text-[13px] cursor-pointer hover:bg-[#FAFAF8]"
                    @click="emit('cancel')"
                >
                    Cancel
                </button>
            </div>
        </form>
    </div>
</template>
