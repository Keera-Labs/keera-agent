<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { SettingsScope, SettingsSectionDefinition } from '@/pages/settings/registry'
import {
    useProjectTaskRules,
    useProjectWorkflow,
    useWorkflowMutations,
    useWorkflows,
    type Workflow,
    type WorkflowStep,
} from '@/queries/workflowsQuery'
import { type SettingsFormSaveState, useSettingsFormStore } from '@/stores/settingsFormStore'
import type { Project } from '@/types/type'

const props = defineProps<{
    scope: SettingsScope
    project: Project | null
    section: SettingsSectionDefinition
}>()

const STEP_LIBRARY: WorkflowStep[] = [
    {
        id: 'build',
        name: 'Build',
        role: 'Software Engineer',
        pass_condition: 'tests pass',
        fail_action: null,
    },
    {
        id: 'self-review',
        name: 'Self-review',
        role: 'Same engineer',
        pass_condition: 'the checklist is complete',
        fail_action: 'back to Build',
    },
    {
        id: 'peer-review',
        name: 'Peer review',
        role: 'Code Reviewer',
        pass_condition: 'the reviewer approves',
        fail_action: 'back to Build',
    },
    {
        id: 'qa',
        name: 'QA',
        role: 'QA',
        pass_condition: 'QA signs off',
        fail_action: 'back to Build',
    },
]

const projectId = computed(() => props.project?.id ?? null)

const { workflows } = useWorkflows()
const { projectWorkflow, isLoading } = useProjectWorkflow(projectId)
const { taskRules } = useProjectTaskRules(projectId)
const { updateProjectWorkflow, resetProjectWorkflow, updateProjectTaskRules } =
    useWorkflowMutations()
const formStore = useSettingsFormStore()

const draftMode = ref<'global' | 'custom'>('global')
const draftWorkflowId = ref<number | null>(null)
const draftCustomSteps = ref<WorkflowStep[]>([])
const draftTaskRules = ref<'warn' | 'enforce'>('warn')
const workflowInitialized = ref(false)
const taskRulesInitialized = ref(false)
const saveState = ref<SettingsFormSaveState>('idle')
const error = ref('')
const resetting = ref(false)

function cloneSteps(steps: WorkflowStep[]): WorkflowStep[] {
    return steps.map(step => ({
        id: step.id,
        name: step.name,
        role: step.role,
        pass_condition: step.pass_condition,
        fail_action: step.fail_action ?? null,
    }))
}

function syncWorkflowDraft() {
    const resolved = projectWorkflow.value
    if (!resolved) return
    draftMode.value = resolved.mode
    draftWorkflowId.value = resolved.workflow_id
    draftCustomSteps.value = cloneSteps(resolved.steps)
}

function syncTaskRulesDraft() {
    if (!taskRules.value) return
    draftTaskRules.value = taskRules.value.task_rules
}

watch(
    projectId,
    () => {
        workflowInitialized.value = false
        taskRulesInitialized.value = false
    },
)

watch(
    projectWorkflow,
    resolved => {
        if (!resolved) return
        if (!workflowInitialized.value || !workflowDirty.value) {
            syncWorkflowDraft()
            workflowInitialized.value = true
        }
    },
    { immediate: true },
)

watch(
    taskRules,
    rules => {
        if (!rules) return
        if (!taskRulesInitialized.value || !taskRulesDirty.value) {
            syncTaskRulesDraft()
            taskRulesInitialized.value = true
        }
    },
    { immediate: true },
)

const selectedGlobalWorkflow = computed<Workflow | null>(() => {
    if (draftWorkflowId.value !== null) {
        const match = workflows.value.find(w => w.id === draftWorkflowId.value)
        if (match) return match
    }
    return workflows.value.find(w => w.is_default) ?? workflows.value[0] ?? null
})

const displayedSteps = computed<WorkflowStep[]>(() => {
    if (draftMode.value === 'custom') {
        return draftCustomSteps.value
    }
    return selectedGlobalWorkflow.value?.steps ?? projectWorkflow.value?.steps ?? []
})

const workflowDirty = computed(() => {
    const resolved = projectWorkflow.value
    if (!resolved) return false
    if (draftMode.value !== resolved.mode) return true
    if (draftMode.value === 'global') {
        return draftWorkflowId.value !== resolved.workflow_id
    }
    return JSON.stringify(draftCustomSteps.value) !== JSON.stringify(cloneSteps(resolved.steps))
})

const taskRulesDirty = computed(() => {
    if (!taskRules.value) return false
    return draftTaskRules.value !== taskRules.value.task_rules
})

const dirty = computed(() => workflowDirty.value || taskRulesDirty.value)

function flowSummary(steps: WorkflowStep[]): string {
    return steps.map(step => step.name).join(' → ')
}

function stepRuleText(step: WorkflowStep): string {
    return `Done when ${step.pass_condition}${step.fail_action ? `. If not, ${step.fail_action}.` : '.'}`
}

function selectMode(mode: 'global' | 'custom') {
    draftMode.value = mode
    if (mode === 'custom' && draftCustomSteps.value.length === 0) {
        draftCustomSteps.value = cloneSteps(selectedGlobalWorkflow.value?.steps ?? [])
    }
}

function selectGlobalWorkflow(workflow: Workflow) {
    draftWorkflowId.value = workflow.id
    if (draftMode.value === 'global') {
        draftCustomSteps.value = cloneSteps(workflow.steps)
    }
}

function addLibraryStep(template: WorkflowStep) {
    const next = [...draftCustomSteps.value]
    const insertAt =
        next.length > 0 && next[next.length - 1].role === 'You' ? next.length - 1 : next.length
    next.splice(insertAt, 0, {
        ...template,
        id: `${template.id}-${next.length + 1}`,
    })
    draftCustomSteps.value = next
}

function removeCustomStep(index: number) {
    if (draftCustomSteps.value.length <= 1) return
    draftCustomSteps.value = draftCustomSteps.value.filter((_, idx) => idx !== index)
}

async function handleResetToGlobal() {
    if (projectId.value === null) return
    resetting.value = true
    error.value = ''
    try {
        await resetProjectWorkflow(projectId.value)
        const defaultWorkflow = workflows.value.find(w => w.is_default) ?? workflows.value[0] ?? null
        draftMode.value = 'global'
        draftWorkflowId.value = defaultWorkflow?.id ?? null
        draftCustomSteps.value = cloneSteps(defaultWorkflow?.steps ?? [])
        saveState.value = 'idle'
    } catch (err) {
        saveState.value = 'error'
        error.value = err instanceof Error ? err.message : 'Failed to reset project workflow'
    } finally {
        resetting.value = false
    }
}

async function save() {
    if (projectId.value === null) return
    saveState.value = 'saving'
    error.value = ''
    try {
        if (workflowDirty.value) {
            const updated = await updateProjectWorkflow(projectId.value, {
                mode: draftMode.value,
                workflow_id: selectedGlobalWorkflow.value?.id ?? draftWorkflowId.value,
                custom_steps: draftMode.value === 'custom' ? draftCustomSteps.value : null,
            })
            draftMode.value = updated.mode
            draftWorkflowId.value = updated.workflow_id
            draftCustomSteps.value = cloneSteps(updated.steps)
        }
        if (taskRulesDirty.value) {
            const updatedRules = await updateProjectTaskRules(
                projectId.value,
                draftTaskRules.value,
            )
            draftTaskRules.value = updatedRules.task_rules
        }
        saveState.value = 'saved'
    } catch (err) {
        saveState.value = 'error'
        error.value = err instanceof Error ? err.message : 'Failed to save workflow settings'
        throw err
    }
}

function discard() {
    error.value = ''
    saveState.value = 'idle'
    syncWorkflowDraft()
    syncTaskRulesDraft()
}

let unregister: (() => void) | null = null

onMounted(() => {
    unregister = formStore.register({
        id: 'workflows-project',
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
    <div
        data-testid="project-workflow-section"
        class="flex-1 min-w-0 overflow-y-auto px-9 pt-[26px] pb-[30px]"
    >
        <div class="flex flex-col gap-1">
            <h2 class="m-0 text-[20px] font-bold tracking-[-0.01em] text-[#1F1F1E]">Workflow</h2>
            <p class="m-0 text-[13px] text-[#6B6A66]">
                Use one of the global workflows, or set custom steps for this project.
            </p>
        </div>

        <div v-if="isLoading && !projectWorkflow" class="pt-6 text-[13px] text-[#6B6A66]">
            Loading project workflow…
        </div>

        <div v-else class="flex flex-col gap-[22px] pt-[18px] max-w-[760px]">
            <div class="flex items-center justify-between gap-3">
                <div
                    role="radiogroup"
                    aria-label="Workflow source"
                    class="inline-flex gap-0.5 p-[3px] rounded-[9px] bg-[#F2F1EE]"
                >
                    <button
                        type="button"
                        role="radio"
                        data-testid="workflow-source-global"
                        :aria-checked="draftMode === 'global'"
                        :class="[
                            'h-7 px-3 border-0 rounded-[7px] text-[12.5px] cursor-pointer transition-colors',
                            draftMode === 'global'
                                ? 'bg-white text-[#1F1F1E] font-semibold shadow-xs'
                                : 'bg-transparent text-[#5F5E5A]',
                        ]"
                        @click="selectMode('global')"
                    >
                        Use a global workflow
                    </button>
                    <button
                        type="button"
                        role="radio"
                        data-testid="workflow-source-custom"
                        :aria-checked="draftMode === 'custom'"
                        :class="[
                            'h-7 px-3 border-0 rounded-[7px] text-[12.5px] cursor-pointer transition-colors',
                            draftMode === 'custom'
                                ? 'bg-white text-[#1F1F1E] font-semibold shadow-xs'
                                : 'bg-transparent text-[#5F5E5A]',
                        ]"
                        @click="selectMode('custom')"
                    >
                        Custom for this project
                    </button>
                </div>

                <button
                    v-if="draftMode === 'global' && projectWorkflow?.is_override"
                    type="button"
                    data-testid="project-workflow-reset-global"
                    :disabled="resetting"
                    class="h-8 px-3 border border-[#DEDCD6] rounded-[8px] bg-white text-[#3D3C39] text-[12.5px] cursor-pointer hover:bg-[#FAFAF8] disabled:opacity-50"
                    @click="handleResetToGlobal"
                >
                    Reset to global
                </button>
            </div>

            <div
                v-if="draftMode === 'global'"
                role="radiogroup"
                aria-label="Global workflows"
                class="grid grid-cols-3 gap-2.5"
            >
                <button
                    v-for="workflow in workflows"
                    :key="workflow.id"
                    type="button"
                    role="radio"
                    :data-testid="`project-workflow-card-${workflow.slug}`"
                    :aria-checked="selectedGlobalWorkflow?.id === workflow.id"
                    :class="[
                        'flex flex-col items-start gap-1.5 p-3.5 rounded-[10px] text-left bg-white text-[#1F1F1E] cursor-pointer transition-colors',
                        selectedGlobalWorkflow?.id === workflow.id
                            ? 'border border-[#1F1F1E] shadow-xs'
                            : 'border border-[#E7E5E0] hover:border-[#C9C7C1]',
                    ]"
                    @click="selectGlobalWorkflow(workflow)"
                >
                    <span class="flex items-center gap-2 w-full">
                        <span class="flex-1 text-[13.5px] font-semibold">{{ workflow.name }}</span>
                        <span
                            :class="[
                                'shrink-0 w-3.5 h-3.5 rounded-full box-border',
                                selectedGlobalWorkflow?.id === workflow.id
                                    ? 'border-[4px] border-[#1F1F1E]'
                                    : 'border-[1.5px] border-[#C9C7C1]',
                            ]"
                        />
                    </span>
                    <span class="text-[12px] text-[#6B6A66] leading-[1.45]">
                        {{ flowSummary(workflow.steps) }}
                    </span>
                    <span v-if="workflow.is_default" class="text-[11.5px] text-[#9A9893]">
                        Default
                    </span>
                </button>
            </div>

            <div
                v-else
                data-testid="project-workflow-custom-notice"
                class="flex items-center gap-2.5 px-3.5 py-2.5 rounded-[9px] bg-[#FFF6DB] text-[12.5px] text-[#5F4A00]"
            >
                <span class="flex-1">
                    Only this project uses these steps. Started from
                    <strong class="font-semibold">
                        {{ selectedGlobalWorkflow?.name ?? 'Global default' }} </strong
                    >.
                </span>
                <button
                    type="button"
                    data-testid="project-workflow-reset-button"
                    :disabled="resetting"
                    class="p-0 border-0 bg-transparent text-[#1F1F1E] underline underline-offset-[3px] cursor-pointer disabled:opacity-50"
                    @click="handleResetToGlobal"
                >
                    Reset to global
                </button>
            </div>

            <section class="flex flex-col gap-2.5">
                <h4 class="m-0 text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                    {{ draftMode === 'custom' ? 'STEPS FOR THIS PROJECT' : 'STEPS' }}
                </h4>

                <ol class="m-0 p-0 list-none flex flex-col">
                    <li
                        v-for="(step, index) in displayedSteps"
                        :key="`${step.id}-${index}`"
                        :data-testid="`project-workflow-step-${index}`"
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
                                v-if="index < displayedSteps.length - 1"
                                class="flex-1 w-[2px] min-h-[18px] bg-[#EEECE7]"
                            />
                        </span>

                        <span class="flex-1 min-w-0 flex items-start gap-3 pt-0.5 pb-[18px]">
                            <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                                <span class="flex items-baseline gap-2">
                                    <strong class="text-[14px] font-semibold text-[#1F1F1E]">
                                        {{ step.name }}
                                    </strong>
                                    <span class="text-[12.5px] text-[#6B6A66]">
                                        {{ step.role }}
                                    </span>
                                </span>
                                <span class="text-[12.5px] text-[#5F5E5A]">
                                    {{ stepRuleText(step) }}
                                </span>
                            </span>

                            <button
                                v-if="
                                    draftMode === 'custom' &&
                                    step.role !== 'You' &&
                                    displayedSteps.length > 1
                                "
                                type="button"
                                :aria-label="`Remove ${step.name}`"
                                :data-testid="`project-workflow-remove-step-${index}`"
                                class="shrink-0 h-[26px] px-2 border-0 rounded-[6px] bg-transparent text-[#9A9893] hover:bg-[#F2F1EE] hover:text-[#3D3C39] text-[12px] cursor-pointer"
                                @click="removeCustomStep(index)"
                            >
                                Remove
                            </button>
                        </span>
                    </li>
                </ol>

                <div
                    v-if="draftMode === 'custom'"
                    class="flex flex-wrap items-center gap-1.5 ml-[38px]"
                >
                    <span class="text-[12.5px] text-[#6B6A66] mr-1">Add step</span>
                    <button
                        v-for="template in STEP_LIBRARY"
                        :key="template.id"
                        type="button"
                        :data-testid="`project-workflow-add-${template.id}`"
                        class="h-7 px-2.5 border border-[#E2E0DA] rounded-[7px] bg-white text-[#1F1F1E] text-[12.5px] cursor-pointer hover:bg-[#FAFAF8]"
                        @click="addLibraryStep(template)"
                    >
                        + {{ template.name }}
                    </button>
                </div>

                <span v-else class="ml-[38px] text-[12.5px] text-[#9A9893]">
                    Steps come from All projects › Workflows. Switch to Custom to change them for
                    this project only.
                </span>
            </section>

            <section
                data-testid="project-task-rules-section"
                class="flex items-center gap-5 pt-5 border-t border-[#F0EEEA]"
            >
                <div class="flex-1 min-w-0 flex flex-col gap-[3px]">
                    <span class="text-[13.5px] font-semibold text-[#1F1F1E]">
                        Task rules enforcement
                    </span>
                    <span class="text-[12.5px] text-[#6B6A66]">
                        Warn logs task lifecycle violations; enforce blocks illegal transitions and
                        merges.
                    </span>
                    <span
                        v-if="taskRules && !taskRules.ownership_enforceable"
                        class="text-[11.5px] text-[#8A4A0A]"
                    >
                        Some live agents lack a relay token; restart them for full ownership
                        enforcement.
                    </span>
                </div>

                <div
                    role="radiogroup"
                    aria-label="Task rules enforcement"
                    class="shrink-0 inline-flex gap-0.5 p-[3px] rounded-[9px] bg-[#F2F1EE]"
                >
                    <button
                        type="button"
                        role="radio"
                        data-testid="task-rules-warn"
                        :aria-checked="draftTaskRules === 'warn'"
                        :class="[
                            'h-7 px-3 border-0 rounded-[7px] text-[12.5px] cursor-pointer transition-colors',
                            draftTaskRules === 'warn'
                                ? 'bg-white text-[#1F1F1E] font-semibold shadow-xs'
                                : 'bg-transparent text-[#5F5E5A]',
                        ]"
                        @click="draftTaskRules = 'warn'"
                    >
                        Warn
                    </button>
                    <button
                        type="button"
                        role="radio"
                        data-testid="task-rules-enforce"
                        :aria-checked="draftTaskRules === 'enforce'"
                        :class="[
                            'h-7 px-3 border-0 rounded-[7px] text-[12.5px] cursor-pointer transition-colors',
                            draftTaskRules === 'enforce'
                                ? 'bg-white text-[#1F1F1E] font-semibold shadow-xs'
                                : 'bg-transparent text-[#5F5E5A]',
                        ]"
                        @click="draftTaskRules = 'enforce'"
                    >
                        Enforce
                    </button>
                </div>
            </section>
        </div>
    </div>
</template>
