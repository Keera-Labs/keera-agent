<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { projectTileColors, projectTileLetter } from '@/pages/settings/projectTile'
import { useProjectWorkflow, useWorkflows } from '@/queries/workflowsQuery'
import type { TemplateComplexity } from '@/types/agent'
import type { Project } from '@/types/type'
import {
    complexityOption,
    FALLBACK_WORKFLOW_NAME,
    FALLBACK_WORKFLOW_STEPS,
    formatWorkflowStepRule,
    parsePromptParagraphs,
    providerFullLabel,
} from './personaHelpers'

const props = defineProps<{
    scope: 'global' | 'project'
    project: Project | null
    projects: Project[]
    text: string
    provider: string
    complexity: TemplateComplexity
    permissionMode: 'none' | 'plan' | 'skip'
}>()

const previewProjectId = ref<number | null>(props.project?.id ?? props.projects[0]?.id ?? null)

watch(
    () => [props.scope, props.project?.id, props.projects.length],
    () => {
        if (props.scope === 'project' && props.project) {
            previewProjectId.value = props.project.id
            return
        }
        const exists = props.projects.some(p => p.id === previewProjectId.value)
        if (!exists) {
            previewProjectId.value = props.projects[0]?.id ?? null
        }
    },
    { immediate: true },
)

const activePreviewProject = computed<Project | null>(() => {
    if (props.scope === 'project' && props.project) return props.project
    return props.projects.find(p => p.id === previewProjectId.value) ?? props.projects[0] ?? null
})

const activePreviewProjectId = computed<number | null>(() => activePreviewProject.value?.id ?? null)

const { workflows } = useWorkflows()
const { projectWorkflow } = useProjectWorkflow(activePreviewProjectId)

const defaultWorkflow = computed(() =>
    workflows.value.find(w => w.is_default) ?? workflows.value[0] ?? null,
)

const resolvedWorkflowName = computed(() => {
    const pw = projectWorkflow.value
    if (pw) {
        if (pw.mode === 'custom') return 'Custom'
        if (pw.workflow_name) return pw.workflow_name
    }
    return defaultWorkflow.value?.name ?? FALLBACK_WORKFLOW_NAME
})

const resolvedWorkflowSteps = computed(() => {
    const pw = projectWorkflow.value
    if (pw && pw.steps.length > 0) {
        return pw.steps.map(step => ({
            name: step.name,
            rule: formatWorkflowStepRule(step),
        }))
    }
    const def = defaultWorkflow.value
    if (def && def.steps.length > 0) {
        return def.steps.map(step => ({
            name: step.name,
            rule: formatWorkflowStepRule(step),
        }))
    }
    return FALLBACK_WORKFLOW_STEPS
})

const workflowStepNames = computed(() =>
    resolvedWorkflowSteps.value.map(step => step.name).join(' → '),
)

const variables = computed<Record<string, string>>(() => ({
    '{project.name}': activePreviewProject.value?.name ?? 'Current Project',
    '{repo.path}': activePreviewProject.value?.path ?? '~/code/project',
    '{base.branch}': activePreviewProject.value?.base_branch || 'main',
    '{workflow.steps}': workflowStepNames.value,
}))

const paragraphs = computed(() => parsePromptParagraphs(props.text, variables.value))

const metaLine = computed(() => {
    const providerPart = props.provider === 'auto'
        ? 'Provider from AI Models'
        : providerFullLabel(props.provider)
    const complexityPart = complexityOption(props.complexity).chipLabel
    const modePart = props.permissionMode === 'plan'
        ? ' · Plan mode'
        : props.permissionMode === 'skip'
            ? ' · Skip permissions'
            : ''
    const projectPart = props.scope === 'global' && activePreviewProject.value
        ? ` · ${activePreviewProject.value.name}`
        : ''
    return `${providerPart} · ${complexityPart}${modePart}${projectPart}`
})

const workflowTitle = computed(
    () => `WORKFLOW · ${resolvedWorkflowName.value.toUpperCase()} — ADDED AUTOMATICALLY`,
)
</script>

<template>
    <div
        data-testid="prompt-preview"
        class="flex flex-col border border-[#E7E5E0] rounded-[10px] bg-white overflow-hidden"
    >
        <div class="flex items-center gap-2 px-4 py-2.5 border-b border-[#F0EEEA] bg-[#FAFAF8] text-[12px] text-[#6B6A66]">
            <span class="flex-1 truncate" data-testid="prompt-preview-meta">{{ metaLine }}</span>
            <template v-if="scope === 'global' && projects.length > 0">
                <span class="shrink-0">Shown for</span>
                <button
                    v-for="item in projects"
                    :key="item.id"
                    type="button"
                    :aria-label="item.name"
                    :title="item.name"
                    :data-preview-project="item.slug"
                    class="w-5 h-5 rounded-[6px] inline-flex items-center justify-center text-[10px] font-extrabold border-0 p-0 cursor-pointer shrink-0 transition-opacity"
                    :style="{
                        background: projectTileColors(item.slug, item.color).bg,
                        color: projectTileColors(item.slug, item.color).fg,
                        opacity: activePreviewProject?.id === item.id ? '1' : '0.35',
                        boxShadow: activePreviewProject?.id === item.id ? '0 0 0 2px #FFFFFF, 0 0 0 3.5px #1F1F1E' : 'none',
                    }"
                    @click="previewProjectId = item.id"
                >
                    {{ projectTileLetter(item.name) }}
                </button>
            </template>
        </div>

        <div class="flex flex-col gap-3 px-5 py-[18px] text-[14px] leading-[1.65] text-[#1F1F1E]">
            <p
                v-if="paragraphs.length === 0"
                class="m-0 text-[13px] text-[#9A9893] italic"
            >
                No system prompt configured yet.
            </p>
            <p
                v-for="(segments, pIdx) in paragraphs"
                :key="pIdx"
                class="m-0 whitespace-pre-line"
            >
                <span
                    v-for="(seg, sIdx) in segments"
                    :key="sIdx"
                    :class="
                        seg.kind === 'var'
                            ? 'px-[5px] py-[1px] rounded-[5px] bg-[#FFF4D1] text-[#6B4E00] font-medium'
                            : seg.kind === 'code'
                                ? 'font-mono text-[12.5px] px-[5px] py-[1px] rounded-[5px] bg-[#F2F1EE]'
                                : ''
                    "
                >{{ seg.text }}</span>
            </p>

            <div class="flex flex-col gap-2 mt-1 px-3.5 py-3 border-l-[3px] border-[#E8710A] rounded-r-[8px] bg-[#FFF6EC]">
                <span
                    data-testid="prompt-preview-workflow-title"
                    class="text-[11.5px] font-semibold tracking-[0.05em] text-[#B4570A]"
                >
                    {{ workflowTitle }}
                </span>
                <ol
                    data-testid="prompt-preview-workflow-steps"
                    class="m-0 pl-5 list-decimal flex flex-col gap-[3px] text-[13px] text-[#3D3C39]"
                >
                    <li v-for="step in resolvedWorkflowSteps" :key="step.name">
                        <strong class="font-semibold text-[#1F1F1E]">{{ step.name }}</strong> — {{ step.rule }}
                    </li>
                </ol>
            </div>
        </div>
    </div>
</template>
