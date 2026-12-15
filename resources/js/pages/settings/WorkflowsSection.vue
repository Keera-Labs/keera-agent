<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { SettingsScope, SettingsSectionDefinition } from '@/pages/settings/registry'
import {
    useWorkflowMutations,
    useWorkflows,
    type Workflow,
    type WorkflowStep,
} from '@/queries/workflowsQuery'
import { type SettingsFormSaveState, useSettingsFormStore } from '@/stores/settingsFormStore'
import type { Project } from '@/types/type'

defineProps<{
    scope: SettingsScope
    project: Project | null
    section: SettingsSectionDefinition
}>()

const ROLE_OPTIONS = ['Software Engineer', 'Same engineer', 'Code Reviewer', 'QA', 'PM', 'You']

interface WorkflowDraft {
    id: number | null
    name: string
    description: string
    is_builtin: boolean
    is_default: boolean
    steps: WorkflowStep[]
}

const { workflows, isLoading } = useWorkflows()
const { createWorkflow, updateWorkflow, deleteWorkflow } = useWorkflowMutations()
const formStore = useSettingsFormStore()

const selectedId = ref<number | null>(null)
const isCreatingNew = ref(false)
const draft = ref<WorkflowDraft | null>(null)
const saveState = ref<SettingsFormSaveState>('idle')
const error = ref('')
const editingField = ref<{ index: number; field: 'pass_condition' | 'fail_action' } | null>(null)
const expandedStepIndex = ref<number | null>(null)
const openMenuIndex = ref<number | null>(null)

function cloneSteps(steps: WorkflowStep[]): WorkflowStep[] {
    return steps.map(step => ({
        id: step.id,
        name: step.name,
        role: step.role,
        pass_condition: step.pass_condition,
        fail_action: step.fail_action ?? null,
    }))
}

function draftFromWorkflow(workflow: Workflow): WorkflowDraft {
    return {
        id: workflow.id,
        name: workflow.name,
        description: workflow.description,
        is_builtin: workflow.is_builtin,
        is_default: workflow.is_default,
        steps: cloneSteps(workflow.steps),
    }
}

const selectedWorkflow = computed<Workflow | null>(() => {
    if (isCreatingNew.value) return null
    return workflows.value.find(w => w.id === selectedId.value) ?? workflows.value[0] ?? null
})

watch(
    workflows,
    list => {
        if (isCreatingNew.value || list.length === 0) return
        const current = list.find(w => w.id === selectedId.value)
        if (!current) {
            selectedId.value = list[0].id
            draft.value = draftFromWorkflow(list[0])
        } else if (!dirty.value) {
            draft.value = draftFromWorkflow(current)
        }
    },
    { immediate: true },
)

const dirty = computed(() => {
    if (!draft.value) return false
    if (isCreatingNew.value) return true
    const original = selectedWorkflow.value
    if (!original) return false
    return (
        draft.value.name !== original.name ||
        draft.value.description !== original.description ||
        draft.value.is_default !== original.is_default ||
        JSON.stringify(draft.value.steps) !== JSON.stringify(cloneSteps(original.steps))
    )
})

function flowSummary(steps: WorkflowStep[]): string {
    return steps.map(step => step.name).join(' → ')
}

function selectWorkflow(workflow: Workflow) {
    isCreatingNew.value = false
    selectedId.value = workflow.id
    draft.value = draftFromWorkflow(workflow)
    editingField.value = null
    expandedStepIndex.value = null
    openMenuIndex.value = null
    error.value = ''
    saveState.value = 'idle'
}

function startNewWorkflow() {
    isCreatingNew.value = true
    selectedId.value = null
    editingField.value = null
    expandedStepIndex.value = 0
    openMenuIndex.value = null
    error.value = ''
    saveState.value = 'idle'
    draft.value = {
        id: null,
        name: 'Custom workflow',
        description: '',
        is_builtin: false,
        is_default: false,
        steps: [
            {
                id: 'build',
                name: 'Build',
                role: 'Software Engineer',
                pass_condition: 'tests pass',
                fail_action: null,
            },
            {
                id: 'merge',
                name: 'Merge',
                role: 'You',
                pass_condition: 'you approve the PR',
                fail_action: 'ask me',
            },
        ],
    }
}

function startInlineEdit(index: number, field: 'pass_condition' | 'fail_action') {
    openMenuIndex.value = null
    editingField.value = { index, field }
}

function finishInlineEdit() {
    if (editingField.value && draft.value) {
        const step = draft.value.steps[editingField.value.index]
        if (step && editingField.value.field === 'fail_action' && !step.fail_action?.trim()) {
            step.fail_action = null
        }
    }
    editingField.value = null
}

function toggleStepMenu(index: number) {
    openMenuIndex.value = openMenuIndex.value === index ? null : index
}

function toggleStepEditor(index: number) {
    openMenuIndex.value = null
    expandedStepIndex.value = expandedStepIndex.value === index ? null : index
}

function moveStep(index: number, delta: number) {
    if (!draft.value) return
    const target = index + delta
    if (target < 0 || target >= draft.value.steps.length) return
    const next = [...draft.value.steps]
    const [moved] = next.splice(index, 1)
    next.splice(target, 0, moved)
    draft.value.steps = next
    openMenuIndex.value = null
}

function duplicateStep(index: number) {
    if (!draft.value) return
    const source = draft.value.steps[index]
    const copy: WorkflowStep = {
        ...source,
        id: `${source.id || 'step'}-${Date.now()}`,
        name: `${source.name} copy`,
    }
    const next = [...draft.value.steps]
    next.splice(index + 1, 0, copy)
    draft.value.steps = next
    openMenuIndex.value = null
}

function removeStep(index: number) {
    if (!draft.value || draft.value.steps.length <= 1) return
    draft.value.steps = draft.value.steps.filter((_, idx) => idx !== index)
    if (expandedStepIndex.value === index) expandedStepIndex.value = null
    openMenuIndex.value = null
}

function addStep() {
    if (!draft.value) return
    const nextStep: WorkflowStep = {
        id: `step-${draft.value.steps.length + 1}`,
        name: 'Review',
        role: 'Code Reviewer',
        pass_condition: 'checks pass',
        fail_action: 'back to Build',
    }
    const insertAt =
        draft.value.steps.length > 0 &&
        draft.value.steps[draft.value.steps.length - 1].role === 'You'
            ? draft.value.steps.length - 1
            : draft.value.steps.length
    const next = [...draft.value.steps]
    next.splice(insertAt, 0, nextStep)
    draft.value.steps = next
    expandedStepIndex.value = insertAt
}

function setAsDefault() {
    if (!draft.value) return
    draft.value.is_default = true
}

async function handleDeleteCurrent() {
    if (!draft.value || draft.value.id === null || draft.value.is_builtin) return
    saveState.value = 'saving'
    error.value = ''
    try {
        await deleteWorkflow(draft.value.id)
        selectedId.value = null
        saveState.value = 'idle'
    } catch (err) {
        saveState.value = 'error'
        error.value = err instanceof Error ? err.message : 'Failed to delete workflow'
    }
}

async function save() {
    if (!draft.value) return
    saveState.value = 'saving'
    error.value = ''
    try {
        if (isCreatingNew.value || draft.value.id === null) {
            const created = await createWorkflow({
                name: draft.value.name,
                description: draft.value.description,
                steps: draft.value.steps,
                is_default: draft.value.is_default,
            })
            isCreatingNew.value = false
            selectedId.value = created.id
            draft.value = draftFromWorkflow(created)
        } else {
            const updated = await updateWorkflow(draft.value.id, {
                name: draft.value.name,
                description: draft.value.description,
                steps: draft.value.steps,
                is_default: draft.value.is_default,
            })
            draft.value = draftFromWorkflow(updated)
        }
        saveState.value = 'saved'
    } catch (err) {
        saveState.value = 'error'
        error.value = err instanceof Error ? err.message : 'Failed to save workflow'
        throw err
    }
}

function discard() {
    error.value = ''
    saveState.value = 'idle'
    editingField.value = null
    expandedStepIndex.value = null
    openMenuIndex.value = null
    if (isCreatingNew.value) {
        isCreatingNew.value = false
        const fallback = workflows.value[0] ?? null
        selectedId.value = fallback?.id ?? null
        draft.value = fallback ? draftFromWorkflow(fallback) : null
        return
    }
    if (selectedWorkflow.value) {
        draft.value = draftFromWorkflow(selectedWorkflow.value)
    }
}

let unregister: (() => void) | null = null

onMounted(() => {
    unregister = formStore.register({
        id: 'workflows-global',
        dirty: () => dirty.value,
        saveState: () => saveState.value,
        error: () => error.value,
        save,
        discard,
    })
})

onBeforeUnmount(() => {
    unregister?.()
})
</script>

<template>
    <div data-testid="workflows-section" class="flex-1 min-w-0 min-h-0 flex">
        <div
            class="shrink-0 w-[256px] flex flex-col gap-1 px-3 py-[22px] border-r border-[#EEECE7] overflow-y-auto"
        >
            <div class="flex items-center px-2 pb-2.5">
                <h2 class="flex-1 m-0 text-[15px] font-bold text-[#1F1F1E]">Workflows</h2>
                <button
                    type="button"
                    aria-label="New workflow"
                    data-testid="new-workflow-button"
                    class="w-7 h-7 border-0 rounded-[7px] bg-transparent text-[#3D3C39] text-[18px] leading-none cursor-pointer hover:bg-[#F2F1EE]"
                    @click="startNewWorkflow"
                >
                    +
                </button>
            </div>

            <div v-if="isLoading && workflows.length === 0" class="px-2 text-[12.5px] text-[#6B6A66]">
                Loading workflows…
            </div>

            <button
                v-for="workflow in workflows"
                :key="workflow.id"
                type="button"
                :data-testid="`workflow-list-item-${workflow.slug}`"
                :aria-current="!isCreatingNew && selectedWorkflow?.id === workflow.id ? 'true' : undefined"
                :class="[
                    'flex flex-col items-start gap-[3px] w-full px-3 py-2.5 border-0 rounded-[9px] text-[13px] text-left cursor-pointer transition-colors',
                    !isCreatingNew && selectedWorkflow?.id === workflow.id
                        ? 'bg-[#FFF6DB] text-[#1F1F1E]'
                        : 'bg-transparent text-[#1F1F1E] hover:bg-[#FAFAF8]',
                ]"
                @click="selectWorkflow(workflow)"
            >
                <span class="flex items-center gap-1.5 w-full">
                    <span class="font-semibold truncate">{{ workflow.name }}</span>
                    <span
                        v-if="workflow.is_default"
                        class="text-[10px] font-semibold uppercase tracking-[0.04em] text-[#8A4A0A] bg-[#FFF1E3] rounded px-1.5 py-0.5"
                    >
                        Default
                    </span>
                </span>
                <span class="text-[12px] text-[#6B6A66] leading-[1.35]">
                    {{ flowSummary(workflow.steps) }}
                </span>
            </button>

            <div
                v-if="isCreatingNew && draft"
                data-testid="workflow-list-item-new"
                class="flex flex-col items-start gap-[3px] w-full px-3 py-2.5 rounded-[9px] text-[13px] text-left bg-[#FFF6DB] text-[#1F1F1E]"
            >
                <span class="font-semibold truncate">{{ draft.name || 'Untitled workflow' }}</span>
                <span class="text-[12px] text-[#6B6A66]">{{ flowSummary(draft.steps) }}</span>
            </div>
        </div>

        <div
            v-if="draft"
            class="flex-1 min-w-0 overflow-y-auto flex flex-col gap-7 px-9 pt-[26px] pb-[30px]"
        >
            <div class="flex items-start gap-4">
                <div class="flex-1 min-w-0 flex flex-col gap-1.5">
                    <input
                        v-model="draft.name"
                        type="text"
                        aria-label="Workflow name"
                        data-testid="workflow-name-input"
                        class="w-full p-0 border-0 bg-transparent text-[20px] font-bold tracking-[-0.01em] text-[#1F1F1E] focus:outline-none focus:ring-0"
                    />
                    <input
                        v-model="draft.description"
                        type="text"
                        aria-label="Workflow description"
                        data-testid="workflow-description-input"
                        placeholder="Describe when projects should use this workflow"
                        class="w-full p-0 border-0 bg-transparent text-[13px] text-[#6B6A66] placeholder:text-[#9A9893] focus:outline-none focus:ring-0"
                    />
                </div>

                <div class="shrink-0 flex items-center gap-2">
                    <button
                        v-if="!draft.is_default"
                        type="button"
                        data-testid="workflow-set-default"
                        class="h-8 px-3 border border-[#DEDCD6] rounded-[8px] bg-white text-[#3D3C39] text-[12.5px] cursor-pointer hover:bg-[#FAFAF8]"
                        @click="setAsDefault"
                    >
                        Set as default
                    </button>
                    <button
                        v-if="!isCreatingNew && !draft.is_builtin"
                        type="button"
                        data-testid="workflow-delete-button"
                        class="h-8 px-3 border border-[#E5C5C3] rounded-[8px] bg-[#FEF3F2] text-[#B42318] text-[12.5px] cursor-pointer hover:bg-[#FEE4E2]"
                        @click="handleDeleteCurrent"
                    >
                        Delete
                    </button>
                </div>
            </div>

            <section class="flex flex-col gap-2.5">
                <h4 class="m-0 text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                    STEPS
                </h4>

                <ol class="m-0 p-0 list-none flex flex-col">
                    <li
                        v-for="(step, index) in draft.steps"
                        :key="`${step.id}-${index}`"
                        :data-testid="`workflow-step-${index}`"
                        class="flex gap-3.5"
                    >
                        <span class="shrink-0 flex flex-col items-center">
                            <span
                                :class="[
                                    'shrink-0 w-6 h-6 rounded-full inline-flex items-center justify-center text-[12px] font-bold',
                                    step.role === 'You'
                                        ? 'bg-[#1F1F1E] text-white'
                                        : 'bg-[#F2F1EE] text-[#3D3C39]',
                                ]"
                            >
                                {{ index + 1 }}
                            </span>
                            <span
                                v-if="index < draft.steps.length - 1"
                                class="flex-1 w-[2px] min-h-[18px] bg-[#EEECE7]"
                            />
                        </span>

                        <div class="flex-1 min-w-0 flex items-start gap-3 pt-0.5 pb-[18px]">
                            <div class="flex-1 min-w-0 flex flex-col gap-1">
                                <div class="flex items-baseline gap-2">
                                    <strong class="text-[14px] font-semibold text-[#1F1F1E]">
                                        {{ step.name }}
                                    </strong>
                                    <span class="text-[12.5px] text-[#6B6A66]">
                                        {{ step.role }}
                                    </span>
                                </div>

                                <div class="text-[12.5px] text-[#5F5E5A] flex flex-wrap items-center gap-1">
                                    <span>Done when</span>
                                    <input
                                        v-if="
                                            editingField?.index === index &&
                                            editingField?.field === 'pass_condition'
                                        "
                                        v-model="step.pass_condition"
                                        type="text"
                                        :data-testid="`step-pass-input-${index}`"
                                        class="h-6 px-1.5 border border-[#DEDCD6] rounded text-[12.5px] text-[#1F1F1E] bg-white"
                                        @blur="finishInlineEdit"
                                        @keydown.enter="finishInlineEdit"
                                    />
                                    <button
                                        v-else
                                        type="button"
                                        :data-testid="`step-pass-btn-${index}`"
                                        class="p-0 border-0 bg-transparent text-[#1F1F1E] underline decoration-[#D6D4CE] underline-offset-[3px] cursor-pointer"
                                        @click="startInlineEdit(index, 'pass_condition')"
                                    >
                                        {{ step.pass_condition }}
                                    </button>

                                    <template
                                        v-if="
                                            step.fail_action ||
                                            (editingField?.index === index &&
                                                editingField?.field === 'fail_action')
                                        "
                                    >
                                        <span>. If not,</span>
                                        <input
                                            v-if="
                                                editingField?.index === index &&
                                                editingField?.field === 'fail_action'
                                            "
                                            v-model="step.fail_action"
                                            type="text"
                                            :data-testid="`step-fail-input-${index}`"
                                            class="h-6 px-1.5 border border-[#DEDCD6] rounded text-[12.5px] text-[#1F1F1E] bg-white"
                                            @blur="finishInlineEdit"
                                            @keydown.enter="finishInlineEdit"
                                        />
                                        <button
                                            v-else
                                            type="button"
                                            :data-testid="`step-fail-btn-${index}`"
                                            class="p-0 border-0 bg-transparent text-[#1F1F1E] underline decoration-[#D6D4CE] underline-offset-[3px] cursor-pointer"
                                            @click="startInlineEdit(index, 'fail_action')"
                                        >
                                            {{ step.fail_action }}
                                        </button>
                                    </template>
                                    <button
                                        v-else
                                        type="button"
                                        :data-testid="`step-add-fail-btn-${index}`"
                                        class="ml-1 p-0 border-0 bg-transparent text-[11.5px] text-[#9A9893] hover:text-[#3D3C39] cursor-pointer"
                                        @click="
                                            step.fail_action = 'back to Build';
                                            startInlineEdit(index, 'fail_action')
                                        "
                                    >
                                        + fail action
                                    </button>
                                </div>

                                <div
                                    v-if="expandedStepIndex === index"
                                    :data-testid="`step-editor-${index}`"
                                    class="mt-2 p-3 rounded-[9px] border border-[#E7E5E0] bg-[#FAFAF8] grid grid-cols-2 gap-2.5 max-w-[520px]"
                                >
                                    <label class="flex flex-col gap-1 text-[11px] font-semibold uppercase tracking-[0.04em] text-[#6B6A66]">
                                        Step name
                                        <input
                                            v-model="step.name"
                                            type="text"
                                            class="h-8 px-2.5 border border-[#DEDCD6] rounded-[7px] bg-white text-[13px] font-normal normal-case tracking-normal text-[#1F1F1E]"
                                        />
                                    </label>
                                    <label class="flex flex-col gap-1 text-[11px] font-semibold uppercase tracking-[0.04em] text-[#6B6A66]">
                                        Role
                                        <select
                                            v-model="step.role"
                                            class="h-8 px-2 border border-[#DEDCD6] rounded-[7px] bg-white text-[13px] font-normal normal-case tracking-normal text-[#1F1F1E]"
                                        >
                                            <option v-for="role in ROLE_OPTIONS" :key="role" :value="role">
                                                {{ role }}
                                            </option>
                                        </select>
                                    </label>
                                </div>
                            </div>

                            <div class="relative shrink-0">
                                <button
                                    type="button"
                                    :aria-label="`More options for ${step.name}`"
                                    :data-testid="`step-menu-btn-${index}`"
                                    class="w-7 h-7 border-0 rounded-[7px] bg-transparent text-[#9A9893] hover:bg-[#F2F1EE] hover:text-[#3D3C39] cursor-pointer"
                                    @click="toggleStepMenu(index)"
                                >
                                    ⋯
                                </button>

                                <div
                                    v-if="openMenuIndex === index"
                                    :data-testid="`step-menu-${index}`"
                                    class="absolute right-0 top-8 z-10 w-40 p-1 bg-white border border-[#E2E0DA] rounded-[9px] shadow-lg flex flex-col gap-0.5"
                                >
                                    <button
                                        type="button"
                                        class="h-8 px-2.5 border-0 rounded-[6px] bg-transparent text-left text-[12.5px] text-[#1F1F1E] hover:bg-[#F2F1EE] cursor-pointer"
                                        @click="toggleStepEditor(index)"
                                    >
                                        {{ expandedStepIndex === index ? 'Close details' : 'Edit step' }}
                                    </button>
                                    <button
                                        type="button"
                                        :disabled="index === 0"
                                        class="h-8 px-2.5 border-0 rounded-[6px] bg-transparent text-left text-[12.5px] text-[#1F1F1E] hover:bg-[#F2F1EE] disabled:opacity-40 cursor-pointer"
                                        @click="moveStep(index, -1)"
                                    >
                                        Move up
                                    </button>
                                    <button
                                        type="button"
                                        :disabled="index === draft.steps.length - 1"
                                        class="h-8 px-2.5 border-0 rounded-[6px] bg-transparent text-left text-[12.5px] text-[#1F1F1E] hover:bg-[#F2F1EE] disabled:opacity-40 cursor-pointer"
                                        @click="moveStep(index, 1)"
                                    >
                                        Move down
                                    </button>
                                    <button
                                        type="button"
                                        class="h-8 px-2.5 border-0 rounded-[6px] bg-transparent text-left text-[12.5px] text-[#1F1F1E] hover:bg-[#F2F1EE] cursor-pointer"
                                        @click="duplicateStep(index)"
                                    >
                                        Duplicate
                                    </button>
                                    <button
                                        type="button"
                                        :disabled="draft.steps.length <= 1"
                                        class="h-8 px-2.5 border-0 rounded-[6px] bg-transparent text-left text-[12.5px] text-[#B42318] hover:bg-[#FEF3F2] disabled:opacity-40 cursor-pointer"
                                        @click="removeStep(index)"
                                    >
                                        Remove step
                                    </button>
                                </div>
                            </div>
                        </div>
                    </li>
                </ol>

                <button
                    type="button"
                    data-testid="add-workflow-step-button"
                    class="self-start ml-[38px] p-0 border-0 bg-transparent text-[#5F5E5A] hover:text-[#1F1F1E] text-[13px] cursor-pointer"
                    @click="addStep"
                >
                    + Add step
                </button>
            </section>
        </div>
    </div>
</template>
