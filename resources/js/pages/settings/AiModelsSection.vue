<script setup lang="ts">
import { usePage } from '@inertiajs/vue3'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
    useGlobalSettings,
    useOpenSettingsDirectory,
    useUpdateGlobalSettings,
} from '@/queries/globalSettingsQuery'
import { useAppLayoutStore } from '@/stores/appLayoutStore'
import { useRemoteControlSettingsStore } from '@/stores/remoteControlSettingsStore'
import { type SettingsFormSaveState, useSettingsFormStore } from '@/stores/settingsFormStore'
import type {
    AIProvider,
    Complexity,
    ComplexityModels,
    ComplexityThinkingLevels,
    GlobalSettings,
    ProviderDistribution,
} from '@/types/provider'
import {
    FALLBACK_PROVIDERS,
    reconcileComplexityModels,
    reconcileThinkingLevels,
} from '@/types/provider'

interface TierRow {
    key: Complexity
    label: string
    hint: string
}

interface ProviderMeta {
    letter: string
    cfgDef: string
    cfgHint: string
    order: number
}

interface ModelsDraft {
    defaultProvider: string
    enforceDefaultProvider: boolean
    providerDistribution: ProviderDistribution
    maxAgents: number
    providerEnabled: Record<string, boolean>
    providerConfigDirs: Record<string, string>
    claudeSeparateConfigPerAgent: boolean
    providerModels: Record<string, string[]>
    complexityModels: Record<string, ComplexityModels>
    complexityThinkingLevels: Record<string, ComplexityThinkingLevels>
}

const MIN_STEPPER_AGENTS = 1
const MAX_STEPPER_AGENTS = 12

const TIER_ROWS: TierRow[] = [
    { key: 'easy', label: 'Easy', hint: 'Small fixes, docs' },
    { key: 'medium', label: 'Medium', hint: 'Most tasks' },
    { key: 'hard', label: 'Hard', hint: 'Large or tricky work' },
]

const PROVIDER_META: Record<string, ProviderMeta> = {
    claude: {
        letter: 'C',
        cfgDef: '~/.claude',
        cfgHint: 'Login, settings, MCP servers and memory. Same as CLAUDE_CONFIG_DIR.',
        order: 0,
    },
    codex: {
        letter: 'X',
        cfgDef: '~/.codex',
        cfgHint: 'config.toml and login.',
        order: 1,
    },
    gemini: {
        letter: 'G',
        cfgDef: '~/.gemini',
        cfgHint: 'settings.json and login.',
        order: 2,
    },
}

const page = usePage<{ global_settings?: GlobalSettings }>()
const layout = useAppLayoutStore()
const formStore = useSettingsFormStore()
const remoteControl = useRemoteControlSettingsStore()

const settingsQuery = useGlobalSettings()
const updateMutation = useUpdateGlobalSettings()
const openDirectoryMutation = useOpenSettingsDirectory()

const resolvedSettings = computed<GlobalSettings>(
    () => settingsQuery.data.value ?? page.props.global_settings ?? {},
)

const orderedProviders = computed<AIProvider[]>(() => {
    const raw = resolvedSettings.value.providers?.length
        ? resolvedSettings.value.providers
        : FALLBACK_PROVIDERS
    return [...raw].sort((a, b) => {
        const orderA = PROVIDER_META[a.slug]?.order ?? 99
        const orderB = PROVIDER_META[b.slug]?.order ?? 99
        return orderA - orderB
    })
})

function buildDraft(settings: GlobalSettings, providersList: AIProvider[]): ModelsDraft {
    const providerModels: Record<string, string[]> = {}
    const providerEnabled: Record<string, boolean> = {}
    const providerConfigDirs: Record<string, string> = {}
    const complexityModels: Record<string, ComplexityModels> = {}
    const complexityThinkingLevels: Record<string, ComplexityThinkingLevels> = {}

    for (const provider of providersList) {
        const list = [...(settings.provider_models?.[provider.slug] ?? provider.models)]
        providerModels[provider.slug] = list
        providerEnabled[provider.slug] =
            settings.provider_enabled?.[provider.slug] ?? provider.enabled ?? true
        providerConfigDirs[provider.slug] =
            settings.provider_config_dirs?.[provider.slug]
            ?? provider.config_dir
            ?? PROVIDER_META[provider.slug]?.cfgDef
            ?? ''
        complexityModels[provider.slug] = reconcileComplexityModels(
            provider.slug,
            list,
            settings.complexity_models?.[provider.slug] ?? {},
        )
        complexityThinkingLevels[provider.slug] = reconcileThinkingLevels(
            provider.thinking_levels ?? [],
            settings.complexity_thinking_levels?.[provider.slug] ?? {},
        )
    }

    const defaultProvider = settings.default_provider ?? providersList[0]?.slug ?? 'codex'
    providerEnabled[defaultProvider] = true

    return {
        defaultProvider,
        enforceDefaultProvider: settings.enforce_default_provider ?? false,
        providerDistribution: settings.provider_distribution ?? 'default',
        maxAgents: settings.max_agents_per_project ?? 10,
        providerEnabled,
        providerConfigDirs,
        claudeSeparateConfigPerAgent: settings.claude_separate_config_per_agent ?? false,
        providerModels,
        complexityModels,
        complexityThinkingLevels,
    }
}

function serializeDraft(value: ModelsDraft): string {
    return JSON.stringify(value)
}

const savedSnapshot = ref<ModelsDraft>(buildDraft(resolvedSettings.value, orderedProviders.value))
const draft = ref<ModelsDraft>(buildDraft(resolvedSettings.value, orderedProviders.value))
const openProvider = ref<string | null>(draft.value.defaultProvider || orderedProviders.value[0]?.slug || null)
const modelInputs = ref<Record<string, string>>({})
const openFolderErrors = ref<Record<string, string>>({})
const saveState = ref<SettingsFormSaveState>('idle')
const error = ref('')

const isDirty = computed(() => serializeDraft(draft.value) !== serializeDraft(savedSnapshot.value))

watch(
    [resolvedSettings, orderedProviders],
    ([nextSettings, nextProviders]) => {
        const fresh = buildDraft(nextSettings, nextProviders)
        if (!isDirty.value) {
            draft.value = buildDraft(nextSettings, nextProviders)
        }
        savedSnapshot.value = fresh
    },
)

const distributionHint = computed(() =>
    draft.value.providerDistribution === 'default'
        ? 'They use the default provider.'
        : 'Keera picks for each agent: the provider with the most usage left that has a model for the task’s difficulty, spreading work when they’re equal.',
)

const isAutoDistribution = computed(() => draft.value.providerDistribution !== 'default')

function providerLetter(provider: AIProvider): string {
    return PROVIDER_META[provider.slug]?.letter ?? provider.name.slice(0, 1).toUpperCase()
}

function providerCfgHint(slug: string): string {
    return PROVIDER_META[slug]?.cfgHint ?? 'Provider configuration directory.'
}

function providerCliStatusText(provider: AIProvider): string {
    if (provider.cli_status) return provider.cli_status
    if (provider.cli_available === false) return `Not installed · ${provider.slug} CLI not found`
    return `Connected · ${provider.name} CLI found`
}

function cleanModels(slug: string): string[] {
    return (draft.value.providerModels[slug] ?? []).map(m => m.trim()).filter(Boolean)
}

function resolvedTierModels(slug: string): ComplexityModels {
    return reconcileComplexityModels(slug, cleanModels(slug), draft.value.complexityModels[slug] ?? {})
}

function resolvedTierThinking(provider: AIProvider): ComplexityThinkingLevels {
    return reconcileThinkingLevels(
        provider.thinking_levels ?? [],
        draft.value.complexityThinkingLevels[provider.slug] ?? {},
    )
}

function collapsedSummary(slug: string): string {
    const tiers = resolvedTierModels(slug)
    const unique = Array.from(new Set([tiers.easy, tiers.medium, tiers.hard].filter(Boolean)))
    return unique.join(' · ')
}

function isProviderEnabled(slug: string): boolean {
    return draft.value.providerEnabled[slug] ?? true
}

function selectDefaultProvider(slug: string) {
    draft.value = {
        ...draft.value,
        defaultProvider: slug,
        providerEnabled: { ...draft.value.providerEnabled, [slug]: true },
    }
}

function toggleEnforceDefaultProvider() {
    draft.value = {
        ...draft.value,
        enforceDefaultProvider: !draft.value.enforceDefaultProvider,
    }
}

function selectDistribution(mode: 'default' | 'auto') {
    draft.value = {
        ...draft.value,
        providerDistribution: mode,
    }
}

function decrementMaxAgents() {
    const next = Math.max(MIN_STEPPER_AGENTS, draft.value.maxAgents - 1)
    draft.value = { ...draft.value, maxAgents: next }
}

function incrementMaxAgents() {
    const next = Math.min(MAX_STEPPER_AGENTS, draft.value.maxAgents + 1)
    draft.value = { ...draft.value, maxAgents: next }
}

function toggleProviderOpen(slug: string) {
    openProvider.value = openProvider.value === slug ? null : slug
}

function toggleProviderEnabled(slug: string) {
    if (slug === draft.value.defaultProvider) return
    const next = !isProviderEnabled(slug)
    draft.value = {
        ...draft.value,
        providerEnabled: { ...draft.value.providerEnabled, [slug]: next },
    }
}

function updateConfigDir(slug: string, value: string) {
    openFolderErrors.value = { ...openFolderErrors.value, [slug]: '' }
    draft.value = {
        ...draft.value,
        providerConfigDirs: { ...draft.value.providerConfigDirs, [slug]: value },
    }
}

async function openConfigFolder(slug: string) {
    const folder = (draft.value.providerConfigDirs[slug] ?? '').trim()
    if (!folder) return
    openFolderErrors.value = { ...openFolderErrors.value, [slug]: '' }
    try {
        await openDirectoryMutation.mutateAsync(folder)
    } catch (err) {
        openFolderErrors.value = {
            ...openFolderErrors.value,
            [slug]: err instanceof Error ? err.message : 'Could not open folder',
        }
    }
}

function toggleRemoteControl() {
    if (remoteControl.ready) {
        remoteControl.setEnabled(!remoteControl.enabled)
    }
}

function toggleSeparateConfigPerAgent() {
    draft.value = {
        ...draft.value,
        claudeSeparateConfigPerAgent: !draft.value.claudeSeparateConfigPerAgent,
    }
}

function setTierModel(slug: string, tier: Complexity, model: string) {
    draft.value = {
        ...draft.value,
        complexityModels: {
            ...draft.value.complexityModels,
            [slug]: { ...resolvedTierModels(slug), [tier]: model },
        },
    }
}

function setTierThinking(provider: AIProvider, tier: Complexity, level: string) {
    draft.value = {
        ...draft.value,
        complexityThinkingLevels: {
            ...draft.value.complexityThinkingLevels,
            [provider.slug]: {
                ...resolvedTierThinking(provider),
                [tier]: level || null,
            },
        },
    }
}

function removeModel(slug: string, modelToRemove: string) {
    const current = draft.value.providerModels[slug] ?? []
    if (current.length <= 1) return
    const remaining = current.filter(m => m !== modelToRemove)
    draft.value = {
        ...draft.value,
        providerModels: { ...draft.value.providerModels, [slug]: remaining },
        complexityModels: {
            ...draft.value.complexityModels,
            [slug]: reconcileComplexityModels(slug, remaining, draft.value.complexityModels[slug] ?? {}),
        },
    }
}

function addModel(slug: string) {
    const candidate = (modelInputs.value[slug] ?? '').trim()
    if (!candidate) return
    const current = draft.value.providerModels[slug] ?? []
    if (!current.includes(candidate)) {
        draft.value = {
            ...draft.value,
            providerModels: { ...draft.value.providerModels, [slug]: [...current, candidate] },
        }
    }
    modelInputs.value = { ...modelInputs.value, [slug]: '' }
}

function openMcpSection() {
    layout.openSettings('mcp', null)
}

async function saveChanges() {
    if (!isDirty.value) return
    saveState.value = 'saving'
    error.value = ''
    try {
        const providerModelsPayload = Object.fromEntries(
            orderedProviders.value.map(p => [p.slug, cleanModels(p.slug)]),
        )
        const complexityModelsPayload = Object.fromEntries(
            orderedProviders.value.map(p => [p.slug, resolvedTierModels(p.slug)]),
        )
        const thinkingLevelsPayload = Object.fromEntries(
            orderedProviders.value.map(p => [p.slug, resolvedTierThinking(p)]),
        )
        const updated = await updateMutation.mutateAsync({
            max_agents_per_project: draft.value.maxAgents,
            default_provider: draft.value.defaultProvider,
            enforce_default_provider: draft.value.enforceDefaultProvider,
            provider_distribution: draft.value.providerDistribution,
            provider_enabled: draft.value.providerEnabled,
            provider_config_dirs: draft.value.providerConfigDirs,
            claude_separate_config_per_agent: draft.value.claudeSeparateConfigPerAgent,
            provider_models: providerModelsPayload,
            complexity_models: complexityModelsPayload,
            complexity_thinking_levels: thinkingLevelsPayload,
        })
        if (typeof updated.max_agents_per_project === 'number') {
            layout.maxAgentsPerProject = updated.max_agents_per_project
        }
        const refreshedProviders = updated.providers?.length
            ? [...updated.providers].sort(
                (a, b) => (PROVIDER_META[a.slug]?.order ?? 99) - (PROVIDER_META[b.slug]?.order ?? 99),
            )
            : orderedProviders.value
        savedSnapshot.value = buildDraft(updated, refreshedProviders)
        draft.value = buildDraft(updated, refreshedProviders)
        saveState.value = 'saved'
    } catch (err) {
        error.value = err instanceof Error ? err.message : 'Could not save AI model settings'
        saveState.value = 'error'
    }
}

function discardChanges() {
    draft.value = JSON.parse(JSON.stringify(savedSnapshot.value))
    openFolderErrors.value = {}
    error.value = ''
    saveState.value = 'idle'
}

let unregisterForm: (() => void) | null = null

onMounted(() => {
    void remoteControl.refresh()
    unregisterForm = formStore.register({
        id: 'ai-models',
        dirty: () => isDirty.value,
        saveState: () => saveState.value,
        error: () => error.value,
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
        data-testid="ai-models-section"
        class="flex-1 min-w-0 overflow-y-auto px-9 pt-[26px] pb-[30px]"
    >
        <div class="max-w-[760px] flex flex-col gap-[30px]">
            <div class="flex flex-col gap-1">
                <h2 class="m-0 text-[20px] font-bold tracking-[-0.01em] text-[#1F1F1E]">AI Models</h2>
                <p class="m-0 text-[13px] text-[#6B6A66]">
                    Which provider agents use, and which model they pick for easy, medium and hard tasks.
                </p>
            </div>

            <div
                v-if="error"
                data-testid="ai-models-error"
                class="px-3.5 py-2.5 rounded-[8px] border border-[#E5C5C3] bg-[#FEF3F2] text-[12.5px] text-[#B42318]"
            >
                {{ error }}
            </div>

            <section class="flex flex-col">
                <h3 class="m-0 mb-1 text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                    DEFAULTS
                </h3>

                <div class="flex items-center gap-5 py-3.5 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span class="text-[13.5px] font-semibold text-[#1F1F1E]">Default provider</span>
                        <span class="text-[12.5px] text-[#6B6A66]">
                            Used by new agents unless their template says otherwise.
                        </span>
                    </span>
                    <div
                        role="radiogroup"
                        aria-label="Default provider"
                        class="flex gap-0.5 p-[3px] rounded-[9px] bg-[#F2F1EE]"
                    >
                        <button
                            v-for="provider in orderedProviders"
                            :key="provider.slug"
                            type="button"
                            role="radio"
                            :aria-checked="draft.defaultProvider === provider.slug"
                            :data-testid="`default-provider-${provider.slug}`"
                            :class="[
                                'h-[30px] px-3 inline-flex items-center gap-1.5 border-0 rounded-[7px] text-[12.5px] cursor-pointer transition-colors',
                                draft.defaultProvider === provider.slug
                                    ? 'bg-white text-[#1F1F1E] font-semibold shadow-[0_1px_2px_rgba(20,20,19,0.12)]'
                                    : 'bg-transparent text-[#5F5E5A] hover:text-[#1F1F1E]',
                            ]"
                            @click="selectDefaultProvider(provider.slug)"
                        >
                            {{ provider.name }}
                        </button>
                    </div>
                </div>

                <div class="flex items-center gap-5 py-3.5 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span class="text-[13.5px] font-semibold text-[#1F1F1E]">
                            Only use the default provider
                        </span>
                        <span class="text-[12.5px] text-[#6B6A66]">
                            New agents can’t pick a different provider.
                        </span>
                    </span>
                    <button
                        type="button"
                        role="switch"
                        :aria-checked="draft.enforceDefaultProvider"
                        aria-label="Only use the default provider"
                        data-testid="enforce-default-provider"
                        :class="[
                            'shrink-0 w-[38px] h-[22px] p-0 border-0 rounded-[11px] relative cursor-pointer transition-colors',
                            draft.enforceDefaultProvider ? 'bg-[#1F1F1E]' : 'bg-[#D6D4CE]',
                        ]"
                        @click="toggleEnforceDefaultProvider"
                    >
                        <span
                            :class="[
                                'absolute top-[3px] w-4 h-4 rounded-full bg-white shadow-[0_1px_2px_rgba(0,0,0,0.2)] transition-[left] duration-150',
                                draft.enforceDefaultProvider ? 'left-[19px]' : 'left-[3px]',
                            ]"
                        />
                    </button>
                </div>

                <div class="flex items-center gap-5 py-3.5 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span class="text-[13.5px] font-semibold text-[#1F1F1E]">
                            Agents without a provider
                        </span>
                        <span class="text-[12.5px] text-[#6B6A66]">
                            {{ distributionHint }}
                        </span>
                    </span>
                    <div
                        role="radiogroup"
                        aria-label="Agents without a provider"
                        class="flex gap-0.5 p-[3px] rounded-[9px] bg-[#F2F1EE]"
                    >
                        <button
                            type="button"
                            role="radio"
                            :aria-checked="!isAutoDistribution"
                            data-testid="distribution-default"
                            :class="[
                                'h-[30px] px-3 inline-flex items-center gap-1.5 border-0 rounded-[7px] text-[12.5px] cursor-pointer transition-colors',
                                !isAutoDistribution
                                    ? 'bg-white text-[#1F1F1E] font-semibold shadow-[0_1px_2px_rgba(20,20,19,0.12)]'
                                    : 'bg-transparent text-[#5F5E5A] hover:text-[#1F1F1E]',
                            ]"
                            @click="selectDistribution('default')"
                        >
                            Use default
                        </button>
                        <button
                            type="button"
                            role="radio"
                            :aria-checked="isAutoDistribution"
                            data-testid="distribution-auto"
                            :class="[
                                'h-[30px] px-3 inline-flex items-center gap-1.5 border-0 rounded-[7px] text-[12.5px] cursor-pointer transition-colors',
                                isAutoDistribution
                                    ? 'bg-white text-[#1F1F1E] font-semibold shadow-[0_1px_2px_rgba(20,20,19,0.12)]'
                                    : 'bg-transparent text-[#5F5E5A] hover:text-[#1F1F1E]',
                            ]"
                            @click="selectDistribution('auto')"
                        >
                            Auto
                        </button>
                    </div>
                </div>

                <div class="flex items-center gap-5 py-3.5 border-b border-[#F0EEEA]">
                    <span class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <span class="text-[13.5px] font-semibold text-[#1F1F1E]">Maximum agents</span>
                        <span class="text-[12.5px] text-[#6B6A66]">
                            How many agents can run at once across all projects. Extra tasks wait in the queue.
                        </span>
                    </span>
                    <div
                        role="group"
                        aria-label="Maximum agents"
                        class="flex items-center border border-[#E2E0DA] rounded-[8px] bg-white"
                    >
                        <button
                            type="button"
                            aria-label="Fewer agents"
                            data-testid="max-agents-dec"
                            :disabled="draft.maxAgents <= MIN_STEPPER_AGENTS"
                            class="w-[30px] h-[30px] p-0 border-0 bg-transparent text-[#3D3C39] text-[16px] cursor-pointer disabled:opacity-40 disabled:cursor-default"
                            @click="decrementMaxAgents"
                        >
                            −
                        </button>
                        <span
                            aria-live="polite"
                            data-testid="max-agents-value"
                            class="min-w-8 text-center text-[13.5px] font-semibold tabular-nums text-[#1F1F1E]"
                        >
                            {{ draft.maxAgents }}
                        </span>
                        <button
                            type="button"
                            aria-label="More agents"
                            data-testid="max-agents-inc"
                            :disabled="draft.maxAgents >= MAX_STEPPER_AGENTS"
                            class="w-[30px] h-[30px] p-0 border-0 bg-transparent text-[#3D3C39] text-[16px] cursor-pointer disabled:opacity-40 disabled:cursor-default"
                            @click="incrementMaxAgents"
                        >
                            +
                        </button>
                    </div>
                </div>
            </section>

            <section class="flex flex-col gap-2.5">
                <h3 class="m-0 text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                    PROVIDERS
                </h3>

                <div
                    v-for="provider in orderedProviders"
                    :key="provider.slug"
                    :data-testid="`provider-card-${provider.slug}`"
                    :class="[
                        'px-4 py-3.5 rounded-[12px] border bg-white transition-opacity',
                        openProvider === provider.slug
                            ? 'border-[#DEDCD6] shadow-[0_1px_3px_rgba(20,20,19,0.06)]'
                            : 'border-[#EEECE7]',
                        !isProviderEnabled(provider.slug) ? 'opacity-60' : '',
                    ]"
                >
                    <div class="flex items-center gap-3">
                        <button
                            type="button"
                            :aria-expanded="openProvider === provider.slug"
                            :data-testid="`provider-toggle-${provider.slug}`"
                            class="flex-1 min-w-0 flex items-center gap-3 p-0 border-0 bg-transparent text-left cursor-pointer"
                            @click="toggleProviderOpen(provider.slug)"
                        >
                            <span
                                class="shrink-0 w-[34px] h-[34px] rounded-[9px] inline-flex items-center justify-center text-[14px] font-extrabold bg-[#F2F1EE] text-[#3D3C39]"
                            >
                                {{ providerLetter(provider) }}
                            </span>
                            <span class="flex-1 min-w-0 flex flex-col gap-0.5">
                                <span class="flex items-center gap-2">
                                    <strong class="text-[14px] font-semibold text-[#1F1F1E]">
                                        {{ provider.name }}
                                    </strong>
                                    <span
                                        v-if="draft.defaultProvider === provider.slug"
                                        class="text-[10.5px] font-bold tracking-[0.04em] text-[#6B4700] bg-[#FFF1CC] rounded-[4px] px-1.5 py-px"
                                    >
                                        DEFAULT
                                    </span>
                                </span>
                                <span
                                    :data-testid="`provider-cli-status-${provider.slug}`"
                                    :class="[
                                        'text-[12px]',
                                        provider.cli_available === false ? 'text-[#B42318]' : 'text-[#237A2F]',
                                    ]"
                                >
                                    {{ providerCliStatusText(provider) }}
                                </span>
                            </span>
                            <span
                                v-if="openProvider !== provider.slug"
                                class="text-[12.5px] text-[#6B6A66] truncate max-w-[260px]"
                            >
                                {{ collapsedSummary(provider.slug) }}
                            </span>
                            <span
                                aria-hidden="true"
                                :class="[
                                    'shrink-0 text-[#9A9893] text-[16px] transition-transform duration-150',
                                    openProvider === provider.slug ? 'rotate-90' : '',
                                ]"
                            >
                                ›
                            </span>
                        </button>

                        <button
                            type="button"
                            role="switch"
                            :aria-checked="isProviderEnabled(provider.slug)"
                            :aria-label="`Enable ${provider.name}`"
                            :data-testid="`provider-enabled-${provider.slug}`"
                            :disabled="draft.defaultProvider === provider.slug"
                            :title="
                                draft.defaultProvider === provider.slug
                                    ? 'Default provider must stay enabled'
                                    : undefined
                            "
                            :class="[
                                'shrink-0 w-[38px] h-[22px] p-0 border-0 rounded-[11px] relative transition-colors',
                                isProviderEnabled(provider.slug) ? 'bg-[#1F1F1E]' : 'bg-[#D6D4CE]',
                                draft.defaultProvider === provider.slug
                                    ? 'cursor-not-allowed'
                                    : 'cursor-pointer',
                            ]"
                            @click="toggleProviderEnabled(provider.slug)"
                        >
                            <span
                                :class="[
                                    'absolute top-[3px] w-4 h-4 rounded-full bg-white shadow-[0_1px_2px_rgba(0,0,0,0.2)] transition-[left] duration-150',
                                    isProviderEnabled(provider.slug) ? 'left-[19px]' : 'left-[3px]',
                                ]"
                            />
                        </button>
                    </div>

                    <div
                        v-if="openProvider === provider.slug"
                        :data-testid="`provider-body-${provider.slug}`"
                        class="flex flex-col"
                    >
                        <div class="flex flex-col mt-3.5 pt-1 border-t border-[#F0EEEA]">
                            <div class="flex items-center gap-4 py-2.5">
                                <span class="flex-1 min-w-0 flex flex-col gap-0.5">
                                    <span class="text-[13px] font-semibold text-[#1F1F1E]">Config folder</span>
                                    <span class="text-[12px] text-[#6B6A66]">
                                        {{ providerCfgHint(provider.slug) }}
                                    </span>
                                    <span
                                        v-if="openFolderErrors[provider.slug]"
                                        class="text-[11.5px] text-[#B42318]"
                                    >
                                        {{ openFolderErrors[provider.slug] }}
                                    </span>
                                </span>
                                <input
                                    type="text"
                                    :aria-label="`${provider.name} config folder`"
                                    :data-testid="`provider-config-dir-${provider.slug}`"
                                    :value="draft.providerConfigDirs[provider.slug] ?? ''"
                                    class="w-[200px] h-8 box-border px-2.5 border border-[#DEDCD6] rounded-[8px] bg-white font-mono text-[12.5px] text-[#1F1F1E] outline-none focus:border-[#1F1F1E]"
                                    @input="updateConfigDir(provider.slug, ($event.target as HTMLInputElement).value)"
                                >
                                <button
                                    type="button"
                                    :data-testid="`provider-open-dir-${provider.slug}`"
                                    class="h-8 px-3 border border-[#DEDCD6] rounded-[8px] bg-white text-[#1F1F1E] text-[12.5px] cursor-pointer hover:bg-[#FAFAF8]"
                                    @click="openConfigFolder(provider.slug)"
                                >
                                    Open
                                </button>
                            </div>

                            <template v-if="provider.slug === 'claude'">
                                <div class="flex items-center gap-4 py-2.5 border-t border-[#F6F5F2]">
                                    <span class="flex-1 min-w-0 flex flex-col gap-0.5">
                                        <span class="text-[13px] font-semibold text-[#1F1F1E]">MCP servers</span>
                                        <span class="text-[12px] text-[#6B6A66]">
                                            Managed in the MCP section for all providers.
                                        </span>
                                    </span>
                                    <button
                                        type="button"
                                        data-testid="claude-go-to-mcp"
                                        class="h-[30px] px-3 border border-[#DEDCD6] rounded-[8px] bg-white text-[#1F1F1E] text-[12.5px] cursor-pointer hover:bg-[#FAFAF8]"
                                        @click="openMcpSection"
                                    >
                                        Go to MCP
                                    </button>
                                </div>

                                <div class="flex items-center gap-4 py-2.5 border-t border-[#F6F5F2]">
                                    <span class="flex-1 min-w-0 flex flex-col gap-0.5">
                                        <span class="text-[13px] font-semibold text-[#1F1F1E]">
                                            Enable Remote Control for all sessions
                                        </span>
                                        <span
                                            v-if="remoteControl.loadError"
                                            data-testid="claude-remote-control-error"
                                            class="text-[12px] text-[#B42318]"
                                        >
                                            {{ remoteControl.loadError }}
                                        </span>
                                        <span v-else class="text-[12px] text-[#6B6A66]">
                                            Applies to new Claude sessions; saved in
                                            <code class="font-mono">{{ remoteControl.configPath }}</code>.
                                        </span>
                                    </span>
                                    <button
                                        type="button"
                                        role="switch"
                                        :aria-checked="remoteControl.enabled"
                                        aria-label="Enable Remote Control for all sessions"
                                        data-testid="claude-remote-control"
                                        :disabled="!remoteControl.ready"
                                        :class="[
                                            'shrink-0 w-[38px] h-[22px] p-0 border-0 rounded-[11px] relative transition-colors',
                                            remoteControl.enabled ? 'bg-[#1F1F1E]' : 'bg-[#D6D4CE]',
                                            remoteControl.ready ? 'cursor-pointer' : 'opacity-45 cursor-default',
                                        ]"
                                        @click="toggleRemoteControl"
                                    >
                                        <span
                                            :class="[
                                                'absolute top-[3px] w-4 h-4 rounded-full bg-white shadow-[0_1px_2px_rgba(0,0,0,0.2)] transition-[left] duration-150',
                                                remoteControl.enabled ? 'left-[19px]' : 'left-[3px]',
                                            ]"
                                        />
                                    </button>
                                </div>

                                <div class="flex items-center gap-4 py-2.5 border-t border-[#F6F5F2]">
                                    <span class="flex-1 min-w-0 flex flex-col gap-0.5">
                                        <span class="text-[13px] font-semibold text-[#1F1F1E]">
                                            Separate config per agent
                                        </span>
                                        <span class="text-[12px] text-[#6B6A66]">
                                            Each agent gets its own folder so history and sessions don’t mix.
                                        </span>
                                    </span>
                                    <button
                                        type="button"
                                        role="switch"
                                        :aria-checked="draft.claudeSeparateConfigPerAgent"
                                        aria-label="Separate config per agent"
                                        data-testid="claude-separate-config"
                                        :class="[
                                            'shrink-0 w-[38px] h-[22px] p-0 border-0 rounded-[11px] relative cursor-pointer transition-colors',
                                            draft.claudeSeparateConfigPerAgent ? 'bg-[#1F1F1E]' : 'bg-[#D6D4CE]',
                                        ]"
                                        @click="toggleSeparateConfigPerAgent"
                                    >
                                        <span
                                            :class="[
                                                'absolute top-[3px] w-4 h-4 rounded-full bg-white shadow-[0_1px_2px_rgba(0,0,0,0.2)] transition-[left] duration-150',
                                                draft.claudeSeparateConfigPerAgent ? 'left-[19px]' : 'left-[3px]',
                                            ]"
                                        />
                                    </button>
                                </div>
                            </template>
                        </div>

                        <div
                            class="grid grid-cols-[110px_minmax(0,1fr)_minmax(0,1fr)] gap-x-3 gap-y-2 items-center mt-1.5 pt-3.5 border-t border-[#F0EEEA]"
                        >
                            <span />
                            <span class="text-[11.5px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                                MODEL
                            </span>
                            <span class="text-[11.5px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                                THINKING
                            </span>

                            <template v-for="tier in TIER_ROWS" :key="tier.key">
                                <span class="flex flex-col gap-px">
                                    <span class="text-[13px] font-semibold text-[#1F1F1E]">{{ tier.label }}</span>
                                    <span class="text-[11.5px] text-[#6B6A66]">{{ tier.hint }}</span>
                                </span>
                                <div class="relative">
                                    <select
                                        :aria-label="`${provider.name} ${tier.label} model`"
                                        :value="resolvedTierModels(provider.slug)[tier.key]"
                                        class="w-full h-[34px] appearance-none pl-2.5 pr-7 border border-[#E2E0DA] rounded-[8px] bg-white font-mono text-[12.5px] text-[#1F1F1E] cursor-pointer outline-none focus:border-[#1F1F1E]"
                                        @change="setTierModel(provider.slug, tier.key, ($event.target as HTMLSelectElement).value)"
                                    >
                                        <option
                                            v-for="model in cleanModels(provider.slug)"
                                            :key="model"
                                            :value="model"
                                        >
                                            {{ model }}
                                        </option>
                                    </select>
                                    <span
                                        aria-hidden="true"
                                        class="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-[#9A9893] text-[11px]"
                                    >
                                        ▾
                                    </span>
                                </div>
                                <div class="relative">
                                    <select
                                        :aria-label="`${provider.name} ${tier.label} thinking level`"
                                        :value="resolvedTierThinking(provider)[tier.key] ?? ''"
                                        :disabled="!(provider.thinking_levels?.length)"
                                        class="w-full h-[34px] appearance-none pl-2.5 pr-7 border border-[#E2E0DA] rounded-[8px] bg-white text-[12.5px] text-[#1F1F1E] cursor-pointer outline-none focus:border-[#1F1F1E] disabled:opacity-50"
                                        @change="setTierThinking(provider, tier.key, ($event.target as HTMLSelectElement).value)"
                                    >
                                        <option value="">Default</option>
                                        <option
                                            v-for="level in provider.thinking_levels ?? []"
                                            :key="level"
                                            :value="level"
                                        >
                                            {{ level }}
                                        </option>
                                    </select>
                                    <span
                                        aria-hidden="true"
                                        class="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-[#9A9893] text-[11px]"
                                    >
                                        ▾
                                    </span>
                                </div>
                            </template>
                        </div>

                        <p
                            v-if="provider.slug === 'gemini'"
                            class="mt-2 mb-0 text-[11.5px] text-[#9A9893]"
                        >
                            Thinking level applies only when Gemini runs through the agy CLI.
                        </p>

                        <div class="flex flex-col gap-2 mt-4 pt-3.5 border-t border-[#F0EEEA]">
                            <div class="flex items-baseline justify-between">
                                <span class="text-[11.5px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                                    MODELS
                                </span>
                                <span class="text-[12px] text-[#9A9893]">
                                    Shown in the dropdowns above
                                </span>
                            </div>
                            <div class="flex flex-col border border-[#EAE8E3] rounded-[8px] overflow-hidden">
                                <div
                                    v-for="model in draft.providerModels[provider.slug] ?? []"
                                    :key="model"
                                    class="h-9 pl-3 pr-1.5 flex items-center justify-between border-b border-[#F0EEEA] font-mono text-[12.5px] text-[#1F1F1E]"
                                >
                                    <span class="truncate">{{ model }}</span>
                                    <button
                                        type="button"
                                        :aria-label="`Remove ${model}`"
                                        :title="`Remove ${model}`"
                                        :disabled="(draft.providerModels[provider.slug] ?? []).length <= 1"
                                        class="w-7 h-7 p-0 inline-flex items-center justify-center border-0 rounded-[6px] bg-transparent text-[#9A9893] hover:text-[#B42318] hover:bg-[#FEF3F2] cursor-pointer disabled:opacity-35 disabled:cursor-default"
                                        @click="removeModel(provider.slug, model)"
                                    >
                                        <svg
                                            width="15"
                                            height="15"
                                            viewBox="0 0 24 24"
                                            fill="none"
                                            stroke="currentColor"
                                            stroke-width="1.8"
                                            stroke-linecap="round"
                                            stroke-linejoin="round"
                                            aria-hidden="true"
                                        >
                                            <path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3" />
                                        </svg>
                                    </button>
                                </div>
                                <div class="h-[38px] pl-3 pr-1.5 flex items-center gap-2 bg-[#FAFAF8]">
                                    <span aria-hidden="true" class="text-[#9A9893] text-[14px]">+</span>
                                    <input
                                        type="text"
                                        :aria-label="`Add a model to ${provider.name}`"
                                        :data-testid="`add-model-input-${provider.slug}`"
                                        placeholder="Add a model ID"
                                        :value="modelInputs[provider.slug] ?? ''"
                                        class="flex-1 min-w-0 border-0 outline-none bg-transparent font-mono text-[12.5px] text-[#1F1F1E] placeholder:text-[#9A9893]"
                                        @input="modelInputs = { ...modelInputs, [provider.slug]: ($event.target as HTMLInputElement).value }"
                                        @keydown.enter.prevent="addModel(provider.slug)"
                                    >
                                    <button
                                        type="button"
                                        :data-testid="`add-model-submit-${provider.slug}`"
                                        class="h-[26px] px-2.5 border border-[#E2E0DA] rounded-[6px] bg-white text-[#1F1F1E] text-[12px] cursor-pointer hover:bg-[#F6F5F2]"
                                        @click="addModel(provider.slug)"
                                    >
                                        Add
                                    </button>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            </section>
        </div>
    </div>
</template>
