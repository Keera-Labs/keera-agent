<script setup lang="ts">
import { router, useHttp, usePage } from '@inertiajs/vue3'
import { computed, ref } from 'vue'
import { cancelBtnClass, flagRowClass, inputClass, labelClass, submitBtnClass, toggleClass } from '@/components/ui/styles'
import type { Complexity, ComplexityModels, ComplexityThinkingLevels, GlobalSettings, ProviderDistribution } from '@/types/provider'
import { FALLBACK_PROVIDERS, reconcileComplexityModels, reconcileThinkingLevels } from '@/types/provider'
import { errorMessage, throwValidationError } from '@/utils/http'

const COMPLEXITY_LABELS: [Complexity, string][] = [
    ['easy', 'Easy'],
    ['medium', 'Medium'],
    ['hard', 'Complex / Hard'],
]

const DISTRIBUTION_MODES: [ProviderDistribution, string, string][] = [
    ['default', 'Default provider', 'Agents without an explicit provider use the default provider.'],
    ['even', 'Distribute evenly', 'Agents without an explicit provider go to the selected provider with the fewest agents in the project.'],
]

type SavedProviderSettings = {
    provider_models: Record<string, string[]>
    default_provider: string
    enforce_default_provider: boolean
    provider_distribution: ProviderDistribution
    distribution_providers: string[]
    complexity_models: Record<string, Partial<ComplexityModels>>
    complexity_thinking_levels?: Record<string, Partial<ComplexityThinkingLevels>>
}

const page = usePage<{ global_settings?: GlobalSettings }>()
const settings = page.props.global_settings
const providers = computed(() => page.props.global_settings?.providers ?? FALLBACK_PROVIDERS)

const models = ref<Record<string, string[]>>(
    Object.fromEntries(providers.value.map(provider => [provider.slug, [...provider.models]])),
)
const defaultProvider = ref(settings?.default_provider ?? 'codex')
const enforceDefaultProvider = ref(settings?.enforce_default_provider ?? false)
const providerDistribution = ref<ProviderDistribution>(settings?.provider_distribution ?? 'default')
const distributionProviders = ref<string[]>(settings?.distribution_providers ?? providers.value.map(provider => provider.slug))
const complexityModels = ref<Record<string, Partial<ComplexityModels>>>({ ...(settings?.complexity_models ?? {}) })
const thinkingLevels = ref<Record<string, Partial<ComplexityThinkingLevels>>>({ ...(settings?.complexity_thinking_levels ?? {}) })
const saving = ref(false)
const saved = ref(false)
const error = ref('')

function cleanModels(list: string[] | undefined): string[] {
    return (list ?? []).map(model => model.trim()).filter(Boolean)
}

// Re-resolved on every render so a tier never points at a model that was just removed from the list.
function resolvedComplexityModels(slug: string): ComplexityModels {
    return reconcileComplexityModels(slug, cleanModels(models.value[slug]), complexityModels.value[slug] ?? {})
}

function setTier(slug: string, complexity: Complexity, model: string) {
    complexityModels.value = {
        ...complexityModels.value,
        [slug]: { ...resolvedComplexityModels(slug), [complexity]: model },
    }
}

function supportedThinkingLevels(slug: string): string[] {
    return providers.value.find(provider => provider.slug === slug)?.thinking_levels ?? []
}

function resolvedThinkingLevels(slug: string): ComplexityThinkingLevels {
    return reconcileThinkingLevels(supportedThinkingLevels(slug), thinkingLevels.value[slug] ?? {})
}

function setThinkingLevel(slug: string, complexity: Complexity, level: string) {
    thinkingLevels.value = {
        ...thinkingLevels.value,
        [slug]: { ...resolvedThinkingLevels(slug), [complexity]: level || null },
    }
}

function toggleDistributionProvider(slug: string) {
    distributionProviders.value = distributionProviders.value.includes(slug)
        ? distributionProviders.value.filter(selected => selected !== slug)
        : [...distributionProviders.value, slug]
}

function addModel(slug: string) {
    models.value = { ...models.value, [slug]: [...(models.value[slug] ?? []), ''] }
}

function removeModel(slug: string, index: number) {
    models.value = { ...models.value, [slug]: models.value[slug].filter((_, i) => i !== index) }
}

async function save() {
    if (providerDistribution.value === 'even' && !distributionProviders.value.length) {
        error.value = 'Select at least one provider to distribute agents across'
        return
    }
    saving.value = true
    saved.value = false
    error.value = ''
    try {
        const data = await useHttp<object, SavedProviderSettings>({
            provider_models: Object.fromEntries(
                providers.value.map(provider => [provider.slug, cleanModels(models.value[provider.slug])]),
            ),
            default_provider: defaultProvider.value,
            enforce_default_provider: enforceDefaultProvider.value,
            provider_distribution: providerDistribution.value,
            distribution_providers: distributionProviders.value,
            complexity_models: Object.fromEntries(
                providers.value.map(provider => [provider.slug, resolvedComplexityModels(provider.slug)]),
            ),
            complexity_thinking_levels: Object.fromEntries(
                providers.value.map(provider => [provider.slug, resolvedThinkingLevels(provider.slug)]),
            ),
        }).patch('/api/global-settings', { onError: throwValidationError })
        models.value = data.provider_models
        defaultProvider.value = data.default_provider
        enforceDefaultProvider.value = data.enforce_default_provider
        providerDistribution.value = data.provider_distribution
        distributionProviders.value = data.distribution_providers
        complexityModels.value = data.complexity_models
        thinkingLevels.value = data.complexity_thinking_levels ?? {}
        saved.value = true
        router.reload({ only: ['global_settings'] })
    } catch (e) {
        error.value = errorMessage(e, 'Save failed', 'Network error')
    } finally {
        saving.value = false
    }
}
</script>

<template>
    <div class="flex-1 overflow-y-auto p-6">
        <div class="max-w-[680px] flex flex-col gap-4">
            <div>
                <h2 class="m-0 text-zinc-900 text-ui-15 font-semibold">Provider settings</h2>
                <p class="mt-1 mb-0 text-zinc-500 text-ui-12">
                    Choose the default provider, how new agents are distributed across providers, each provider's models, and the model and thinking level used for each task complexity.
                </p>
            </div>
            <span v-if="error" class="text-danger text-ui-12">{{ error }}</span>
            <section class="border border-stroke rounded-md bg-canvas p-4 flex flex-col gap-3">
                <label class="flex flex-col gap-1.5 max-w-[320px]">
                    <span :class="labelClass">Default provider</span>
                    <select v-model="defaultProvider" aria-label="Default provider" :class="inputClass">
                        <option v-for="provider in providers" :key="provider.slug" :value="provider.slug">{{ provider.name }}</option>
                    </select>
                </label>
                <div :class="flagRowClass" @click="enforceDefaultProvider = !enforceDefaultProvider">
                    <div>
                        <div class="text-ui-12 font-medium text-zinc-700">Enforce default provider</div>
                        <div class="text-ui-10 text-zinc-400">New agents must use the configured default provider.</div>
                    </div>
                    <button
                        type="button"
                        aria-label="Enforce default provider"
                        :aria-pressed="enforceDefaultProvider"
                        :class="toggleClass(enforceDefaultProvider)"
                    >
                        <span
                            :class="[
                                'absolute top-[3px] w-3 h-3 rounded-full bg-white transition-[left] duration-150',
                                enforceDefaultProvider ? 'left-[17px]' : 'left-[3px]',
                            ]"
                        />
                    </button>
                </div>
            </section>
            <section class="border border-stroke rounded-md bg-canvas p-4 flex flex-col gap-3">
                <span :class="labelClass">Provider distribution</span>
                <div role="radiogroup" aria-label="Provider distribution" class="flex flex-col gap-2">
                    <label
                        v-for="[mode, title, hint] in DISTRIBUTION_MODES"
                        :key="mode"
                        class="flex items-start gap-2 cursor-pointer"
                    >
                        <input
                            v-model="providerDistribution"
                            type="radio"
                            name="provider-distribution"
                            :value="mode"
                            :aria-label="title"
                            class="mt-0.5 accent-zinc-900"
                        >
                        <span>
                            <span class="block text-ui-12 font-medium text-zinc-700">{{ title }}</span>
                            <span class="block text-ui-10 text-zinc-400">{{ hint }}</span>
                        </span>
                    </label>
                </div>
                <div v-if="providerDistribution === 'even'" class="flex flex-col gap-1.5">
                    <span :class="labelClass">Distribute across</span>
                    <div class="flex flex-wrap gap-4">
                        <label v-for="provider in providers" :key="provider.slug" class="flex items-center gap-1.5 cursor-pointer text-ui-12 text-zinc-700">
                            <input
                                type="checkbox"
                                :aria-label="`Distribute to ${provider.name}`"
                                :checked="distributionProviders.includes(provider.slug)"
                                class="accent-zinc-900"
                                @change="toggleDistributionProvider(provider.slug)"
                            >
                            {{ provider.name }}
                        </label>
                    </div>
                    <span v-if="enforceDefaultProvider" class="text-ui-10 text-danger">
                        Turn off "Enforce default provider" to distribute agents evenly.
                    </span>
                </div>
            </section>
            <section
                v-for="provider in providers"
                :key="provider.slug"
                class="border border-stroke rounded-md bg-canvas p-4 flex flex-col gap-2.5"
            >
                <div class="flex items-center justify-between">
                    <span class="text-zinc-900 text-ui-13 font-semibold">{{ provider.name }}</span>
                    <span class="font-mono text-zinc-400 text-ui-10">{{ provider.slug }}</span>
                </div>
                <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <div v-for="[complexity, label] in COMPLEXITY_LABELS" :key="complexity" class="flex flex-col gap-1.5 min-w-0">
                        <span :class="labelClass">{{ label }}</span>
                        <select
                            :aria-label="`${provider.name} ${label} model`"
                            :value="resolvedComplexityModels(provider.slug)[complexity]"
                            :class="[inputClass, 'w-full']"
                            @change="setTier(provider.slug, complexity, ($event.target as HTMLSelectElement).value)"
                        >
                            <option v-for="model in cleanModels(models[provider.slug])" :key="model" :value="model">{{ model }}</option>
                        </select>
                        <select
                            v-if="supportedThinkingLevels(provider.slug).length"
                            :aria-label="`${provider.name} ${label} thinking level`"
                            :value="resolvedThinkingLevels(provider.slug)[complexity] ?? ''"
                            :class="[inputClass, 'w-full']"
                            @change="setThinkingLevel(provider.slug, complexity, ($event.target as HTMLSelectElement).value)"
                        >
                            <option value="">Default thinking</option>
                            <option v-for="level in supportedThinkingLevels(provider.slug)" :key="level" :value="level">{{ level }} thinking</option>
                        </select>
                    </div>
                </div>
                <span v-if="provider.slug === 'gemini'" class="text-ui-10 text-zinc-400">
                    Thinking level applies only when Gemini runs through the agy CLI.
                </span>
                <span :class="labelClass">Models</span>
                <div v-for="(model, index) in models[provider.slug] ?? []" :key="`${provider.slug}-${index}`" class="flex gap-2">
                    <input
                        v-model="models[provider.slug][index]"
                        :aria-label="`${provider.name} model ${index + 1}`"
                        :class="[inputClass, 'flex-1']"
                    >
                    <button
                        type="button"
                        :class="[cancelBtnClass, 'w-9']"
                        :aria-label="`Remove ${model}`"
                        @click="removeModel(provider.slug, index)"
                    >×</button>
                </div>
                <button type="button" :class="[cancelBtnClass, 'self-start']" @click="addModel(provider.slug)">+ Add model</button>
            </section>
            <button type="button" :disabled="saving" :class="[submitBtnClass, 'self-start min-w-[130px]']" @click="save">
                {{ saving ? 'Saving…' : saved ? 'Saved ✓' : 'Save provider settings' }}
            </button>
        </div>
    </div>
</template>
