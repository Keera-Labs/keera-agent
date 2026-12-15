<script setup lang="ts">
import { usePage } from '@inertiajs/vue3'
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import type { SettingsScope, SettingsSectionDefinition } from '@/pages/settings/registry'
import useAllProjects from '@/queries/allProjectsQuery'
import { type AgentTemplatePayload, useScopedAgentTemplates } from '@/queries/agentTemplatesQuery'
import { useScopedPermissions } from '@/queries/permissionsQuery'
import { useAppLayoutStore } from '@/stores/appLayoutStore'
import { type SettingsFormSaveState, useSettingsFormStore } from '@/stores/settingsFormStore'
import type { AgentTemplate, TemplateComplexity } from '@/types/agent'
import type { Project } from '@/types/type'
import DefaultPermissionsSubsection from './agents/DefaultPermissionsSubsection.vue'
import {
    COMPLEXITY_OPTIONS,
    complexityOption,
    personaInitials,
    personaPalette,
    PROMPT_VARIABLES,
    PROVIDER_OPTIONS,
    providerFullLabel,
    providerLabel,
} from './agents/personaHelpers'
import PromptPreview from './agents/PromptPreview.vue'

const props = defineProps<{
    scope: SettingsScope
    project: Project | null
    section: SettingsSectionDefinition
}>()

const page = usePage<{ projects?: Project[] }>()
const layout = useAppLayoutStore()
const formStore = useSettingsFormStore()
const allProjects = useAllProjects(true)

const projects = computed<Project[]>(() =>
    allProjects.value.length > 0 ? allProjects.value : (page.props.projects ?? []),
)

const isProjectScope = computed(() => props.scope === 'project' && props.project !== null)
const scopedProjectId = computed<number | null>(() =>
    isProjectScope.value ? (props.project?.id ?? null) : null,
)

const {
    templates,
    isLoading: templatesLoading,
    createTemplate,
    updateTemplate,
    deleteTemplate,
    resetAllOverrides,
    syncDefaults,
} = useScopedAgentTemplates(scopedProjectId)

const {
    permissions,
    isLoading: permissionsLoading,
    updatePermissions,
} = useScopedPermissions(scopedProjectId)

const activeView = ref<'persona' | 'permissions'>('persona')
const selectedId = ref<number | null>(null)
const isNew = ref(false)
const promptTab = ref<'edit' | 'preview'>('edit')
const promptOverrideUnlocked = ref(false)
const showVarMenu = ref(false)
const promptTextarea = ref<HTMLTextAreaElement | null>(null)
const confirmingDelete = ref(false)
const saveState = ref<SettingsFormSaveState>('idle')
const errorMessage = ref('')

const draft = reactive({
    name: '',
    agent_type: 'software_engineer',
    description: '',
    provider: 'auto',
    complexity: 'auto' as TemplateComplexity,
    plan_mode: false,
    dangerously_skip_permissions: false,
    system_prompt: '',
})

const permAllow = ref<string[]>([])
const permDeny = ref<string[]>([])

const selectedTemplate = computed<AgentTemplate | null>(() => {
    if (isNew.value) return null
    if (selectedId.value === null) return templates.value[0] ?? null
    return templates.value.find(t => t.id === selectedId.value) ?? templates.value[0] ?? null
})

function syncDraftFromTemplate(tpl: AgentTemplate | null) {
    if (!tpl) {
        draft.name = 'New agent'
        draft.agent_type = 'software_engineer'
        draft.description = ''
        draft.provider = 'auto'
        draft.complexity = 'auto'
        draft.plan_mode = false
        draft.dangerously_skip_permissions = false
        draft.system_prompt = ''
        promptOverrideUnlocked.value = true
        return
    }
    draft.name = tpl.name
    draft.agent_type = tpl.agent_type
    draft.description = tpl.description ?? ''
    draft.provider = tpl.provider || 'auto'
    draft.complexity = (tpl.complexity ?? 'auto') as TemplateComplexity
    draft.plan_mode = Boolean(tpl.plan_mode)
    draft.dangerously_skip_permissions = !tpl.plan_mode && Boolean(tpl.dangerously_skip_permissions)
    draft.system_prompt = tpl.system_prompt ?? ''
    promptOverrideUnlocked.value =
        !isProjectScope.value
        || Boolean(tpl.overrides?.prompt)
        || (tpl.project_id !== null && tpl.source_template_id === null)
}

watch(
    selectedTemplate,
    tpl => {
        if (isNew.value) return
        if (tpl && selectedId.value !== tpl.id) {
            selectedId.value = tpl.id
        }
        syncDraftFromTemplate(tpl)
        confirmingDelete.value = false
    },
    { immediate: true },
)

watch(
    permissions,
    perms => {
        permAllow.value = [...perms.allow]
        permDeny.value = [...perms.deny]
    },
    { immediate: true },
)

const isProjectOnly = computed(() => {
    const tpl = selectedTemplate.value
    return isProjectScope.value && tpl !== null && tpl.project_id !== null && tpl.source_template_id === null
})

const globalBaseline = computed(() => {
    const tpl = selectedTemplate.value
    if (!tpl || isNew.value || isProjectOnly.value) return null
    if (tpl.global_values) return tpl.global_values
    return {
        provider: tpl.provider || 'auto',
        complexity: (tpl.complexity ?? 'auto') as TemplateComplexity,
        plan_mode: Boolean(tpl.plan_mode),
        dangerously_skip_permissions: Boolean(tpl.dangerously_skip_permissions),
        system_prompt: tpl.system_prompt ?? '',
    }
})

const provIsOverride = computed(() => {
    if (!isProjectScope.value || !globalBaseline.value) return false
    return draft.provider !== globalBaseline.value.provider
})

const complexityIsOverride = computed(() => {
    if (!isProjectScope.value || !globalBaseline.value) return false
    return draft.complexity !== globalBaseline.value.complexity
})

const permissionsIsOverride = computed(() => {
    if (!isProjectScope.value || !globalBaseline.value) return false
    const basePlan = Boolean(globalBaseline.value.plan_mode)
    const baseSkip = !basePlan && Boolean(globalBaseline.value.dangerously_skip_permissions)
    return draft.plan_mode !== basePlan || draft.dangerously_skip_permissions !== baseSkip
})

const promptIsOverride = computed(() => {
    if (!isProjectScope.value || !globalBaseline.value) return false
    return draft.system_prompt.trim() !== (globalBaseline.value.system_prompt ?? '').trim()
})

const showUseGlobalBanner = computed(() =>
    isProjectScope.value && !isNew.value && !isProjectOnly.value && !promptOverrideUnlocked.value,
)

const canResetTemplate = computed(() => {
    if (!isProjectScope.value || isNew.value || !selectedTemplate.value) return false
    if (isProjectOnly.value) return false
    return Boolean(
        selectedTemplate.value.is_override
        || promptOverrideUnlocked.value
        || provIsOverride.value
        || complexityIsOverride.value
        || permissionsIsOverride.value
        || promptIsOverride.value,
    )
})

const hasAnyProjectOverride = computed(() =>
    isProjectScope.value && templates.value.some(t => Boolean(t.is_override)),
)

const permissionMode = computed<'none' | 'plan' | 'skip'>(() => {
    if (draft.plan_mode) return 'plan'
    if (draft.dangerously_skip_permissions) return 'skip'
    return 'none'
})

const personaDirty = computed(() => {
    if (isNew.value) return true
    const tpl = selectedTemplate.value
    if (!tpl) return false
    const basePlan = Boolean(tpl.plan_mode)
    const baseSkip = !basePlan && Boolean(tpl.dangerously_skip_permissions)
    return (
        draft.name !== tpl.name
        || draft.provider !== (tpl.provider || 'auto')
        || draft.complexity !== ((tpl.complexity ?? 'auto') as TemplateComplexity)
        || draft.plan_mode !== basePlan
        || draft.dangerously_skip_permissions !== baseSkip
        || draft.system_prompt.trim() !== (tpl.system_prompt ?? '').trim()
    )
})

const permissionsDirty = computed(() => {
    return (
        JSON.stringify(permAllow.value) !== JSON.stringify(permissions.value.allow)
        || JSON.stringify(permDeny.value) !== JSON.stringify(permissions.value.deny)
    )
})

const isDirty = computed(() => personaDirty.value || permissionsDirty.value)

const personaIntro = computed(() =>
    isProjectScope.value && props.project
        ? `Override an agent’s prompt or permission mode for ${props.project.name} only.`
        : 'Each agent has its own prompt, provider, model and permission mode.',
)

const headerSubtitle = computed(() => {
    if (!isProjectScope.value || !props.project) {
        return 'Global prompt — used in every project unless a project overrides it.'
    }
    if (isNew.value || isProjectOnly.value) {
        return `Project-only agent in ${props.project.name}.`
    }
    if (promptOverrideUnlocked.value || promptIsOverride.value) {
        return `Overridden in ${props.project.name}. The global prompt is not used here.`
    }
    return `Same as global in ${props.project.name}.`
})

const providerHint = computed(() => {
    const base = draft.provider === 'auto'
        ? 'Uses the default or Auto choice from AI Models.'
        : `Always runs on ${providerFullLabel(draft.provider)}.`
    if (provIsOverride.value && globalBaseline.value) {
        return `${base} Global: ${providerLabel(globalBaseline.value.provider)}.`
    }
    return base
})

const complexityHint = computed(() => complexityOption(draft.complexity).hint)

const promptLabel = computed(() => {
    if (!isProjectScope.value || !props.project || isNew.value || isProjectOnly.value) {
        return 'SYSTEM PROMPT'
    }
    if (promptOverrideUnlocked.value || promptIsOverride.value) {
        return `PROMPT FOR ${props.project.name.toUpperCase()}`
    }
    return 'GLOBAL PROMPT (READ ONLY HERE)'
})

function isSelectedTemplate(tpl: AgentTemplate): boolean {
    return activeView.value === 'persona' && !isNew.value && selectedTemplate.value?.id === tpl.id
}

function sidebarName(tpl: AgentTemplate): string {
    return isSelectedTemplate(tpl) ? (draft.name || tpl.name) : tpl.name
}

function sidebarProvider(tpl: AgentTemplate): string {
    return isSelectedTemplate(tpl) ? draft.provider : (tpl.provider || 'auto')
}

function sidebarComplexity(tpl: AgentTemplate): TemplateComplexity | string | undefined {
    return isSelectedTemplate(tpl) ? draft.complexity : tpl.complexity
}

function hasTemplateOverride(tpl: AgentTemplate): boolean {
    if (!isProjectScope.value) return false
    if (selectedTemplate.value?.id === tpl.id && !isNew.value) {
        return Boolean(
            tpl.is_override
            || provIsOverride.value
            || complexityIsOverride.value
            || permissionsIsOverride.value
            || promptIsOverride.value,
        )
    }
    return Boolean(tpl.is_override)
}

function selectPersona(tpl: AgentTemplate) {
    activeView.value = 'persona'
    isNew.value = false
    selectedId.value = tpl.id
    confirmingDelete.value = false
    errorMessage.value = ''
    syncDraftFromTemplate(tpl)
}

function startNewPersona() {
    activeView.value = 'persona'
    isNew.value = true
    selectedId.value = null
    confirmingDelete.value = false
    errorMessage.value = ''
    promptTab.value = 'edit'
    syncDraftFromTemplate(null)
}

function openPermissionsView() {
    activeView.value = 'permissions'
    errorMessage.value = ''
}

function togglePermissionFlag(kind: 'plan' | 'skip') {
    if (kind === 'plan') {
        const next = !draft.plan_mode
        draft.plan_mode = next
        if (next) draft.dangerously_skip_permissions = false
    } else {
        const next = !draft.dangerously_skip_permissions
        draft.dangerously_skip_permissions = next
        if (next) draft.plan_mode = false
    }
}

function startPromptOverride() {
    promptOverrideUnlocked.value = true
    nextTick(() => promptTextarea.value?.focus())
}

function onPromptInput(event: Event) {
    const target = event.target as HTMLTextAreaElement
    draft.system_prompt = target.value
    const cursor = target.selectionStart ?? target.value.length
    showVarMenu.value = cursor > 0 && target.value.slice(cursor - 1, cursor) === '{'
}

function insertPromptVariable(token: string) {
    const el = promptTextarea.value
    if (!el) {
        draft.system_prompt += token
        showVarMenu.value = false
        return
    }
    const start = el.selectionStart ?? draft.system_prompt.length
    const end = el.selectionEnd ?? start
    const hasOpeningBrace = start > 0 && draft.system_prompt[start - 1] === '{'
    const replaceStart = hasOpeningBrace ? start - 1 : start
    draft.system_prompt =
        draft.system_prompt.slice(0, replaceStart) + token + draft.system_prompt.slice(end)
    showVarMenu.value = false
    nextTick(() => {
        const nextPos = replaceStart + token.length
        el.focus()
        el.setSelectionRange(nextPos, nextPos)
    })
}

async function handleResetTemplate() {
    const tpl = selectedTemplate.value
    if (!tpl || !isProjectScope.value) return
    errorMessage.value = ''
    if (!tpl.is_override) {
        syncDraftFromTemplate(tpl)
        return
    }
    saveState.value = 'saving'
    try {
        const sourceId = tpl.source_template_id
        await deleteTemplate.mutateAsync(tpl.id)
        layout.refetchAgentTemplates()
        if (sourceId !== null && sourceId !== undefined) {
            selectedId.value = sourceId
        }
        saveState.value = 'idle'
    } catch (err) {
        saveState.value = 'error'
        errorMessage.value = err instanceof Error ? err.message : 'Failed to reset to global'
    }
}

async function handleDeleteGlobalTemplate() {
    const tpl = selectedTemplate.value
    if (!tpl || tpl.is_builtin) return
    errorMessage.value = ''
    saveState.value = 'saving'
    try {
        await deleteTemplate.mutateAsync(tpl.id)
        layout.refetchAgentTemplates()
        selectedId.value = null
        confirmingDelete.value = false
        saveState.value = 'idle'
    } catch (err) {
        saveState.value = 'error'
        errorMessage.value = err instanceof Error ? err.message : 'Failed to delete agent'
    }
}

async function handleSyncDefaults() {
    errorMessage.value = ''
    saveState.value = 'saving'
    try {
        await syncDefaults.mutateAsync()
        layout.refetchAgentTemplates()
        saveState.value = 'idle'
    } catch (err) {
        saveState.value = 'error'
        errorMessage.value = err instanceof Error ? err.message : 'Failed to sync defaults'
    }
}

async function handleResetAllProjectOverrides() {
    if (!isProjectScope.value) return
    errorMessage.value = ''
    saveState.value = 'saving'
    try {
        await resetAllOverrides.mutateAsync()
        layout.refetchAgentTemplates()
        selectedId.value = null
        saveState.value = 'idle'
    } catch (err) {
        saveState.value = 'error'
        errorMessage.value = err instanceof Error ? err.message : 'Failed to reset overrides'
    }
}

async function saveChanges() {
    errorMessage.value = ''
    if (personaDirty.value && !draft.name.trim()) {
        saveState.value = 'error'
        errorMessage.value = 'Name is required'
        throw new Error(errorMessage.value)
    }

    saveState.value = 'saving'
    try {
        if (personaDirty.value) {
            const payload: AgentTemplatePayload = {
                name: draft.name.trim(),
                agent_type: draft.agent_type,
                description: draft.description.trim() || null,
                provider: draft.provider,
                complexity: draft.complexity,
                plan_mode: draft.plan_mode,
                dangerously_skip_permissions: draft.dangerously_skip_permissions,
                system_prompt: draft.system_prompt.trim() || null,
            }
            if (isNew.value) {
                const created = await createTemplate.mutateAsync(payload)
                isNew.value = false
                if (created?.id) selectedId.value = created.id
            } else if (selectedTemplate.value) {
                const updated = await updateTemplate.mutateAsync({
                    id: selectedTemplate.value.id,
                    payload,
                })
                if (updated?.id) selectedId.value = updated.id
            }
            layout.refetchAgentTemplates()
        }

        if (permissionsDirty.value) {
            await updatePermissions.mutateAsync({
                allow: permAllow.value,
                deny: permDeny.value,
            })
        }

        saveState.value = 'idle'
    } catch (err) {
        saveState.value = 'error'
        errorMessage.value = err instanceof Error ? err.message : 'Failed to save changes'
        throw err
    }
}

function discardChanges() {
    errorMessage.value = ''
    saveState.value = 'idle'
    confirmingDelete.value = false
    if (isNew.value) {
        isNew.value = false
        syncDraftFromTemplate(templates.value[0] ?? null)
    } else {
        syncDraftFromTemplate(selectedTemplate.value)
    }
    permAllow.value = [...permissions.value.allow]
    permDeny.value = [...permissions.value.deny]
}

let unregisterForm: (() => void) | null = null

onMounted(() => {
    unregisterForm = formStore.register({
        id: 'agents-section',
        dirty: () => isDirty.value,
        saveState: () => saveState.value,
        error: () => errorMessage.value,
        save: saveChanges,
        discard: discardChanges,
    })
})

onBeforeUnmount(() => {
    unregisterForm?.()
})
</script>

<template>
    <div
        data-testid="agents-section"
        class="flex-1 min-w-0 min-h-0 flex overflow-hidden"
    >
        <aside class="w-[256px] shrink-0 flex flex-col gap-0.5 py-[22px] px-3 border-r border-[#EEECE7] overflow-y-auto">
            <div class="flex items-center px-2 pb-1">
                <h2 class="flex-1 m-0 text-[15px] font-bold text-[#1F1F1E]">Agents</h2>
            </div>
            <p class="m-0 px-2 pb-3 text-[12px] leading-[1.45] text-[#6B6A66]">
                {{ personaIntro }}
            </p>

            <div v-if="templatesLoading && templates.length === 0" class="px-2 py-2 text-[12px] text-[#9A9893]">
                Loading…
            </div>

            <div class="flex flex-col gap-1.5">
                <button
                    v-for="tpl in templates"
                    :key="tpl.id"
                    type="button"
                    :data-persona-id="tpl.id"
                    :aria-current="activeView === 'persona' && !isNew && selectedTemplate?.id === tpl.id ? 'page' : 'false'"
                    class="flex items-center gap-2.5 w-full min-h-[56px] py-2 px-2.5 rounded-[12px] text-[13px] cursor-pointer text-left transition-colors"
                    :style="
                        activeView === 'persona' && !isNew && selectedTemplate?.id === tpl.id
                            ? {
                                border: `1px solid ${personaPalette(tpl).border}`,
                                background: '#FFFFFF',
                                boxShadow: '0 2px 8px rgba(20,20,19,0.06)',
                            }
                            : {
                                border: '1px solid transparent',
                                background: 'transparent',
                            }
                    "
                    @click="selectPersona(tpl)"
                >
                    <span
                        class="shrink-0 w-[34px] h-[34px] rounded-[10px] inline-flex items-center justify-center text-[12px] font-extrabold tracking-[0.02em]"
                        :style="
                            isSelectedTemplate(tpl)
                                ? { background: personaPalette(tpl).accent, color: '#FFFFFF' }
                                : { background: personaPalette(tpl).bg, color: personaPalette(tpl).accent }
                        "
                    >
                        {{ personaInitials(sidebarName(tpl)) }}
                    </span>
                    <span class="flex-1 min-w-0 flex flex-col gap-1 text-left">
                        <span class="flex items-center gap-1.5 min-w-0">
                            <span class="font-semibold text-[#1F1F1E] truncate">{{ sidebarName(tpl) }}</span>
                            <span
                                v-if="hasTemplateOverride(tpl)"
                                data-testid="persona-override-tag"
                                class="shrink-0 text-[10px] font-bold tracking-[0.04em] text-[#8A4A0A] bg-[#FFF1E3] rounded-[4px] px-[5px] py-[1px]"
                            >
                                OVERRIDE
                            </span>
                        </span>
                        <span class="flex items-center gap-[5px] min-w-0">
                            <span
                                class="shrink-0 h-[18px] px-1.5 inline-flex items-center rounded-[5px] text-[10.5px] font-semibold"
                                :style="
                                    isSelectedTemplate(tpl)
                                        ? { background: personaPalette(tpl).bg, color: personaPalette(tpl).accent }
                                        : { background: '#F2F1EE', color: '#5F5E5A' }
                                "
                            >
                                {{ providerLabel(sidebarProvider(tpl)) }}
                            </span>
                            <span class="text-[11.5px] text-[#6B6A66] truncate">
                                {{ complexityOption(sidebarComplexity(tpl)).chipLabel }}
                            </span>
                        </span>
                    </span>
                </button>

                <button
                    v-if="isNew"
                    type="button"
                    data-testid="new-persona-draft-item"
                    aria-current="page"
                    class="flex items-center gap-2.5 w-full min-h-[56px] py-2 px-2.5 rounded-[12px] text-[13px] cursor-pointer text-left"
                    :style="{
                        border: `1px solid ${personaPalette(draft).border}`,
                        background: '#FFFFFF',
                        boxShadow: '0 2px 8px rgba(20,20,19,0.06)',
                    }"
                >
                    <span
                        class="shrink-0 w-[34px] h-[34px] rounded-[10px] inline-flex items-center justify-center text-[12px] font-extrabold tracking-[0.02em]"
                        :style="{ background: personaPalette(draft).accent, color: '#FFFFFF' }"
                    >
                        {{ personaInitials(draft.name || 'New agent') }}
                    </span>
                    <span class="flex-1 min-w-0 flex flex-col gap-1 text-left">
                        <span class="flex items-center gap-1.5 min-w-0">
                            <span class="font-semibold text-[#1F1F1E] truncate">{{ draft.name || 'New agent' }}</span>
                        </span>
                        <span class="flex items-center gap-[5px] min-w-0">
                            <span
                                class="shrink-0 h-[18px] px-1.5 inline-flex items-center rounded-[5px] text-[10.5px] font-semibold"
                                :style="{ background: personaPalette(draft).bg, color: personaPalette(draft).accent }"
                            >
                                {{ providerLabel(draft.provider) }}
                            </span>
                            <span class="text-[11.5px] text-[#6B6A66] truncate">
                                {{ complexityOption(draft.complexity).chipLabel }}
                            </span>
                        </span>
                    </span>
                </button>

                <button
                    type="button"
                    data-testid="new-persona-btn"
                    class="flex items-center gap-2.5 w-full min-h-[52px] py-2 px-2.5 border border-dashed border-[#D6D4CE] rounded-[12px] bg-transparent text-[#6B6A66] text-[13px] cursor-pointer hover:bg-[#FAFAF8]"
                    @click="startNewPersona"
                >
                    <span class="shrink-0 w-[34px] h-[34px] rounded-[10px] inline-flex items-center justify-center bg-[#F2F1EE] text-[18px] text-[#3D3C39]">
                        +
                    </span>
                    <span>New agent</span>
                </button>
            </div>

            <div class="mt-auto pt-4 flex flex-col gap-1.5">
                <div class="border-t border-[#EEECE7] pt-3">
                    <button
                        type="button"
                        data-testid="default-permissions-nav"
                        :aria-current="activeView === 'permissions' ? 'page' : 'false'"
                        :class="[
                            'flex items-center gap-2.5 w-full min-h-[40px] px-2.5 rounded-[10px] text-[12.5px] cursor-pointer text-left border',
                            activeView === 'permissions'
                                ? 'bg-white border-[#E7E5E0] text-[#1F1F1E] font-semibold shadow-xs'
                                : 'bg-transparent border-transparent text-[#5F5E5A] hover:bg-[#FAFAF8]',
                        ]"
                        @click="openPermissionsView"
                    >
                        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                            <path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z" />
                        </svg>
                        <span class="flex-1 truncate">Default permissions</span>
                        <span
                            v-if="permAllow.length + permDeny.length > 0"
                            class="text-[11px] text-[#6B6A66]"
                        >
                            {{ permAllow.length + permDeny.length }}
                        </span>
                    </button>
                </div>

                <button
                    v-if="!isProjectScope"
                    type="button"
                    data-testid="sync-defaults-btn"
                    class="w-full h-8 px-2.5 rounded-[8px] border border-[#DEDCD6] bg-white text-[#5F5E5A] text-[12px] cursor-pointer hover:bg-[#FAFAF8]"
                    @click="handleSyncDefaults"
                >
                    Sync built-in defaults
                </button>

                <button
                    v-else-if="hasAnyProjectOverride"
                    type="button"
                    data-testid="reset-all-overrides-btn"
                    class="w-full h-8 px-2.5 rounded-[8px] border border-[#F1C4BE] bg-white text-[#B42318] text-[12px] cursor-pointer hover:bg-[#FEF3F2]"
                    @click="handleResetAllProjectOverrides"
                >
                    Reset all to global
                </button>
            </div>
        </aside>

        <div class="flex-1 min-w-0 overflow-y-auto py-[26px] px-9 pb-[30px] flex flex-col gap-5">
            <DefaultPermissionsSubsection
                v-if="activeView === 'permissions'"
                :scope="scope"
                :project="project"
                :allow="permAllow"
                :deny="permDeny"
                :loading="permissionsLoading"
                :error="errorMessage"
                @update:allow="permAllow = $event"
                @update:deny="permDeny = $event"
            />

            <template v-else-if="isNew || selectedTemplate">
                <div class="flex items-start gap-4">
                    <div class="flex-1 min-w-0 flex flex-col gap-1">
                        <h3 class="m-0 text-[20px] font-bold tracking-[-0.01em] text-[#1F1F1E]" data-testid="persona-title">
                            {{ draft.name || 'New agent' }}
                        </h3>
                        <span class="text-[13px] text-[#6B6A66]" data-testid="persona-subtitle">
                            {{ headerSubtitle }}
                        </span>
                    </div>

                    <button
                        v-if="canResetTemplate"
                        type="button"
                        data-testid="reset-to-global-btn"
                        class="shrink-0 h-8 px-3 border border-[#DEDCD6] rounded-[8px] bg-white text-[#3D3C39] text-[12.5px] cursor-pointer hover:bg-[#FAFAF8]"
                        @click="handleResetTemplate"
                    >
                        Reset to global
                    </button>

                    <template v-else-if="!isNew && selectedTemplate && !selectedTemplate.is_builtin && (!isProjectScope || isProjectOnly)">
                        <button
                            v-if="!confirmingDelete"
                            type="button"
                            data-testid="delete-persona-btn"
                            class="shrink-0 h-8 px-3 border border-[#F1C4BE] rounded-[8px] bg-white text-[#B42318] text-[12.5px] cursor-pointer hover:bg-[#FEF3F2]"
                            @click="confirmingDelete = true"
                        >
                            Delete
                        </button>
                        <div v-else class="flex items-center gap-1.5 shrink-0">
                            <button
                                type="button"
                                class="h-8 px-2.5 border border-[#DEDCD6] rounded-[8px] bg-white text-[#3D3C39] text-[12px] cursor-pointer"
                                @click="confirmingDelete = false"
                            >
                                Cancel
                            </button>
                            <button
                                type="button"
                                data-testid="confirm-delete-persona-btn"
                                class="h-8 px-3 border-0 rounded-[8px] bg-[#B42318] text-white text-[12px] font-semibold cursor-pointer"
                                @click="handleDeleteGlobalTemplate"
                            >
                                Confirm delete
                            </button>
                        </div>
                    </template>
                </div>

                <p v-if="errorMessage" data-testid="agents-error" class="m-0 text-[12.5px] text-[#B42318]">
                    {{ errorMessage }}
                </p>

                <div v-if="!isProjectScope || isNew || isProjectOnly" class="flex gap-3">
                    <label class="flex-1 flex flex-col gap-1.5 text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                        NAME
                        <input
                            v-model="draft.name"
                            type="text"
                            data-testid="persona-name-input"
                            class="h-9 box-border px-2.5 border border-[#DEDCD6] rounded-[8px] text-[13px] font-normal tracking-normal text-[#1F1F1E] bg-white outline-[#1F1F1E]"
                        >
                    </label>
                </div>

                <div class="flex flex-col gap-2">
                    <span class="text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66] flex items-center">
                        PROVIDER
                        <span
                            v-if="provIsOverride"
                            data-testid="override-badge-provider"
                            class="ml-2 text-[10px] font-bold text-[#8A4A0A] bg-[#FFF1E3] rounded-[4px] px-[5px] py-[1px] tracking-[0.04em]"
                        >
                            OVERRIDE
                        </span>
                    </span>
                    <div class="flex items-center gap-3 mb-3 flex-wrap">
                        <div
                            role="radiogroup"
                            aria-label="Provider"
                            class="flex gap-0.5 p-[3px] rounded-[9px] bg-[#F2F1EE]"
                        >
                            <button
                                v-for="opt in PROVIDER_OPTIONS"
                                :key="opt.value"
                                type="button"
                                role="radio"
                                :aria-checked="draft.provider === opt.value"
                                :data-provider-option="opt.value"
                                :class="[
                                    'h-[30px] px-3 inline-flex items-center gap-1.5 border-0 rounded-[7px] text-[12.5px] cursor-pointer transition-colors',
                                    draft.provider === opt.value
                                        ? 'bg-white text-[#1F1F1E] font-semibold shadow-[0_1px_2px_rgba(20,20,19,0.12)]'
                                        : 'bg-transparent text-[#5F5E5A]',
                                ]"
                                @click="draft.provider = opt.value"
                            >
                                {{ opt.label }}
                            </button>
                        </div>
                        <span class="text-[12.5px] text-[#6B6A66]" data-testid="provider-hint">
                            {{ providerHint }}
                        </span>
                    </div>

                    <span class="text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66] flex items-center">
                        COMPLEXITY
                        <span
                            v-if="complexityIsOverride"
                            data-testid="override-badge-complexity"
                            class="ml-2 text-[10px] font-bold text-[#8A4A0A] bg-[#FFF1E3] rounded-[4px] px-[5px] py-[1px] tracking-[0.04em]"
                        >
                            OVERRIDE
                        </span>
                    </span>
                    <div class="flex items-center gap-3 flex-wrap">
                        <div
                            role="radiogroup"
                            aria-label="Complexity"
                            class="flex gap-0.5 p-[3px] rounded-[9px] bg-[#F2F1EE]"
                        >
                            <button
                                v-for="opt in COMPLEXITY_OPTIONS"
                                :key="opt.value"
                                type="button"
                                role="radio"
                                :aria-checked="draft.complexity === opt.value"
                                :data-complexity-option="opt.value"
                                :class="[
                                    'h-[30px] px-3 inline-flex items-center gap-1.5 border-0 rounded-[7px] text-[12.5px] cursor-pointer transition-colors',
                                    draft.complexity === opt.value
                                        ? 'bg-white text-[#1F1F1E] font-semibold shadow-[0_1px_2px_rgba(20,20,19,0.12)]'
                                        : 'bg-transparent text-[#5F5E5A]',
                                ]"
                                @click="draft.complexity = opt.value"
                            >
                                {{ opt.label }}
                            </button>
                        </div>
                        <span class="text-[12.5px] text-[#6B6A66]" data-testid="complexity-hint">
                            {{ complexityHint }}
                        </span>
                    </div>
                </div>

                <div
                    v-if="showUseGlobalBanner && selectedTemplate"
                    data-testid="use-global-prompt-banner"
                    class="flex items-center gap-3 py-3 px-3.5 rounded-[10px] bg-[#F6F5F2]"
                >
                    <span class="flex-1 text-[13px] text-[#3D3C39]">
                        This project uses the global {{ selectedTemplate.name }} prompt.
                    </span>
                    <button
                        type="button"
                        data-testid="override-for-project-btn"
                        class="shrink-0 h-8 px-3 border-0 rounded-[8px] bg-[#1F1F1E] text-white text-[12.5px] font-semibold cursor-pointer hover:opacity-90"
                        @click="startPromptOverride"
                    >
                        Override for this project
                    </button>
                </div>

                <div class="flex flex-col gap-2">
                    <span class="text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66] flex items-center">
                        PERMISSIONS
                        <span
                            v-if="permissionsIsOverride"
                            data-testid="override-badge-permissions"
                            class="ml-2 text-[10px] font-bold text-[#8A4A0A] bg-[#FFF1E3] rounded-[4px] px-[5px] py-[1px] tracking-[0.04em]"
                        >
                            OVERRIDE
                        </span>
                    </span>
                    <div class="flex flex-col border border-[#EEECE7] rounded-[10px] overflow-hidden">
                        <label class="flex items-start gap-3 py-3 px-3.5 cursor-pointer">
                            <input
                                type="checkbox"
                                data-testid="flag-plan-mode"
                                :checked="draft.plan_mode"
                                class="shrink-0 w-4 h-4 mt-0.5 accent-[#1F1F1E]"
                                @change="togglePermissionFlag('plan')"
                            >
                            <span class="flex-1 flex flex-col gap-0.5">
                                <span class="text-[13px] font-semibold text-[#1F1F1E]">Plan mode</span>
                                <span class="text-[12px] text-[#6B6A66]">
                                    Reads and plans only. Makes no changes until you approve the plan.
                                </span>
                            </span>
                        </label>
                        <label class="flex items-start gap-3 py-3 px-3.5 border-t border-[#F0EEEA] cursor-pointer">
                            <input
                                type="checkbox"
                                data-testid="flag-skip-permissions"
                                :checked="draft.dangerously_skip_permissions"
                                class="shrink-0 w-4 h-4 mt-0.5 accent-[#B42318]"
                                @change="togglePermissionFlag('skip')"
                            >
                            <span class="flex-1 flex flex-col gap-0.5">
                                <span
                                    :class="[
                                        'text-[13px] font-semibold',
                                        draft.dangerously_skip_permissions ? 'text-[#B42318]' : 'text-[#1F1F1E]',
                                    ]"
                                >
                                    Skip permissions
                                </span>
                                <span class="text-[12px] text-[#6B6A66]">
                                    Never asks before editing files or running commands.
                                </span>
                            </span>
                        </label>
                    </div>

                    <div
                        v-if="draft.dangerously_skip_permissions"
                        role="note"
                        data-testid="skip-permissions-danger-banner"
                        class="flex items-center gap-2 py-[9px] px-3 rounded-[8px] bg-[#FDECEC] text-[#8F1D14] text-[12.5px]"
                    >
                        <span>
                            ⚠ Runs every command without asking. Only use in a throwaway worktree. Same as
                            <span class="font-mono">--dangerously-skip-permissions</span>.
                        </span>
                    </div>
                </div>

                <div class="flex flex-col gap-2">
                    <div class="flex items-center gap-3">
                        <label
                            for="persona-prompt"
                            class="flex-1 text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66] flex items-center"
                        >
                            <span>{{ promptLabel }}</span>
                            <span
                                v-if="promptIsOverride"
                                data-testid="override-badge-prompt"
                                class="ml-2 text-[10px] font-bold text-[#8A4A0A] bg-[#FFF1E3] rounded-[4px] px-[5px] py-[1px] tracking-[0.04em]"
                            >
                                OVERRIDE
                            </span>
                        </label>
                        <div
                            role="tablist"
                            aria-label="Prompt view"
                            class="flex gap-0.5 p-[3px] rounded-[9px] bg-[#F2F1EE]"
                        >
                            <button
                                type="button"
                                role="tab"
                                data-prompt-tab="edit"
                                :aria-selected="promptTab === 'edit'"
                                :class="[
                                    'h-[26px] px-3 inline-flex items-center border-0 rounded-[7px] text-[12.5px] cursor-pointer',
                                    promptTab === 'edit'
                                        ? 'bg-white text-[#1F1F1E] font-semibold shadow-[0_1px_2px_rgba(20,20,19,0.12)]'
                                        : 'bg-transparent text-[#5F5E5A]',
                                ]"
                                @click="promptTab = 'edit'"
                            >
                                Edit
                            </button>
                            <button
                                type="button"
                                role="tab"
                                data-prompt-tab="preview"
                                :aria-selected="promptTab === 'preview'"
                                :class="[
                                    'h-[26px] px-3 inline-flex items-center border-0 rounded-[7px] text-[12.5px] cursor-pointer',
                                    promptTab === 'preview'
                                        ? 'bg-white text-[#1F1F1E] font-semibold shadow-[0_1px_2px_rgba(20,20,19,0.12)]'
                                        : 'bg-transparent text-[#5F5E5A]',
                                ]"
                                @click="promptTab = 'preview'"
                            >
                                Preview
                            </button>
                        </div>
                    </div>

                    <div v-if="promptTab === 'edit'" class="relative flex flex-col gap-1.5">
                        <textarea
                            id="persona-prompt"
                            ref="promptTextarea"
                            data-testid="persona-prompt-textarea"
                            rows="12"
                            :readonly="showUseGlobalBanner"
                            :value="draft.system_prompt"
                            :class="[
                                'resize-y py-3.5 px-4 rounded-[10px] font-mono text-[12.5px] leading-[1.7] border outline-[#1F1F1E]',
                                isProjectScope && !showUseGlobalBanner && !isProjectOnly
                                    ? 'border-[#E8C77A] bg-white text-[#1F1F1E]'
                                    : showUseGlobalBanner
                                        ? 'border-[#E2E0DA] bg-[#FAFAF8] text-[#6B6A66]'
                                        : 'border-[#E2E0DA] bg-white text-[#1F1F1E]',
                            ]"
                            @input="onPromptInput"
                            @keydown.esc="showVarMenu = false"
                        />

                        <div
                            v-if="showVarMenu && !showUseGlobalBanner"
                            data-testid="prompt-variable-menu"
                            class="flex flex-wrap gap-1.5 p-2 rounded-[8px] border border-[#E2E0DA] bg-[#FAFAF8]"
                        >
                            <button
                                v-for="item in PROMPT_VARIABLES"
                                :key="item.token"
                                type="button"
                                :data-insert-var="item.token"
                                class="h-7 px-2 rounded-[6px] border border-[#DEDCD6] bg-white text-[12px] text-[#1F1F1E] font-mono cursor-pointer hover:bg-[#FFF4D1]"
                                @click="insertPromptVariable(item.token)"
                            >
                                {{ item.token }}
                            </button>
                        </div>
                    </div>

                    <PromptPreview
                        v-else
                        :scope="scope"
                        :project="project"
                        :projects="projects"
                        :text="draft.system_prompt"
                        :provider="draft.provider"
                        :complexity="draft.complexity"
                        :permission-mode="permissionMode"
                    />

                    <span class="text-[12px] text-[#6B6A66]">
                        Type <span class="font-mono text-[#3D3C39]">{</span> to insert project name, repo path, base branch or workflow steps. The project’s workflow steps are always added at the end.
                    </span>
                </div>
            </template>

            <div v-else class="flex-1 flex items-center justify-center text-[13px] text-[#9A9893]">
                Select an agent to edit, or create a new one.
            </div>
        </div>
    </div>
</template>
