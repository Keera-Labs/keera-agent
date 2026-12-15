<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
    useProjectPlugins,
    type PluginConfigField,
    type ProjectPluginItem,
} from '@/queries/pluginsQuery'
import { useSettingsFormStore, type SettingsFormSaveState } from '@/stores/settingsFormStore'
import type { Project } from '@/types/type'

const props = defineProps<{
    project: Project | null
}>()

const formStore = useSettingsFormStore()
const { plugins, isLoading, updatePlugin, resetPlugin } = useProjectPlugins(
    () => props.project?.id ?? null,
)

const drafts = ref<Record<string, Record<string, string | boolean>>>({})
const pending = ref<Record<string, boolean>>({})
const saveState = ref<SettingsFormSaveState>('idle')
const error = ref('')

function defaultFieldValue(field: PluginConfigField): string | boolean {
    if (field.default !== undefined) return field.default
    return field.type === 'boolean' ? false : ''
}

function normalizedServerConfig(plugin: ProjectPluginItem): Record<string, string | boolean> {
    const result: Record<string, string | boolean> = {}
    for (const field of plugin.config_schema) {
        const raw = plugin.config?.[field.key]
        if (field.type === 'boolean') {
            result[field.key] = raw === undefined ? Boolean(defaultFieldValue(field)) : Boolean(raw)
        } else {
            result[field.key] = raw === undefined || raw === null ? String(defaultFieldValue(field)) : String(raw)
        }
    }
    return result
}

function syncDraftsFromServer() {
    const next: Record<string, Record<string, string | boolean>> = {}
    for (const plugin of plugins.value) {
        next[plugin.slug] = normalizedServerConfig(plugin)
    }
    drafts.value = next
}

function isPluginConfigDirty(plugin: ProjectPluginItem): boolean {
    const draft = drafts.value[plugin.slug]
    if (!draft) return false
    const server = normalizedServerConfig(plugin)
    return plugin.config_schema.some(field => draft[field.key] !== server[field.key])
}

const isDirty = computed(() => plugins.value.some(plugin => isPluginConfigDirty(plugin)))

watch(
    () => props.project?.id,
    () => {
        drafts.value = {}
        error.value = ''
        saveState.value = 'idle'
        syncDraftsFromServer()
    },
)

watch(
    plugins,
    () => {
        if (!isDirty.value) {
            syncDraftsFromServer()
        }
    },
    { immediate: true },
)

function hasConfigValues(plugin: ProjectPluginItem): boolean {
    return Object.values(plugin.config ?? {}).some(v => v !== null && v !== '' && v !== false)
}

function isCustom(plugin: ProjectPluginItem): boolean {
    return plugin.enabled !== null || hasConfigValues(plugin) || isPluginConfigDirty(plugin)
}

function tileLetter(name: string): string {
    return (name.trim()[0] ?? 'P').toUpperCase()
}

function fieldValue(plugin: ProjectPluginItem, field: PluginConfigField): string | boolean {
    return drafts.value[plugin.slug]?.[field.key] ?? defaultFieldValue(field)
}

function setFieldValue(plugin: ProjectPluginItem, field: PluginConfigField, value: string | boolean) {
    const current = drafts.value[plugin.slug] ?? normalizedServerConfig(plugin)
    drafts.value = {
        ...drafts.value,
        [plugin.slug]: {
            ...current,
            [field.key]: value,
        },
    }
    error.value = ''
    if (saveState.value === 'error') saveState.value = 'idle'
}

async function toggle(plugin: ProjectPluginItem) {
    if (pending.value[plugin.slug]) return
    error.value = ''
    pending.value = { ...pending.value, [plugin.slug]: true }
    try {
        await updatePlugin.mutateAsync({
            slug: plugin.slug,
            payload: { enabled: !plugin.effective_enabled },
        })
    } catch (err) {
        error.value = err instanceof Error ? err.message : `Could not update ${plugin.name}.`
    } finally {
        pending.value = { ...pending.value, [plugin.slug]: false }
    }
}

async function reset(plugin: ProjectPluginItem) {
    if (pending.value[plugin.slug]) return
    error.value = ''
    pending.value = { ...pending.value, [plugin.slug]: true }
    try {
        await resetPlugin.mutateAsync(plugin.slug)
        const next = { ...drafts.value }
        delete next[plugin.slug]
        drafts.value = next
    } catch (err) {
        error.value = err instanceof Error ? err.message : `Could not reset ${plugin.name}.`
    } finally {
        pending.value = { ...pending.value, [plugin.slug]: false }
    }
}

async function saveChanges() {
    const dirtyPlugins = plugins.value.filter(plugin => isPluginConfigDirty(plugin))
    if (!dirtyPlugins.length) return
    saveState.value = 'saving'
    error.value = ''
    try {
        for (const plugin of dirtyPlugins) {
            await updatePlugin.mutateAsync({
                slug: plugin.slug,
                payload: { config: { ...(drafts.value[plugin.slug] ?? {}) } },
            })
        }
        syncDraftsFromServer()
        saveState.value = 'idle'
    } catch (err) {
        saveState.value = 'error'
        error.value = err instanceof Error ? err.message : 'Failed to save plugin settings.'
        throw err
    }
}

function discardChanges() {
    error.value = ''
    saveState.value = 'idle'
    syncDraftsFromServer()
}

let unregister: (() => void) | null = null

onMounted(() => {
    unregister = formStore.register({
        id: 'project-plugins',
        dirty: () => isDirty.value,
        saveState: () => saveState.value,
        error: () => error.value,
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
        v-if="!project"
        data-testid="project-plugins-empty"
        class="flex-1 flex items-center justify-center text-[#6B6A66] text-[13px]"
    >
        Select a project to manage its plugins.
    </div>

    <div v-else class="flex-1 min-w-0 overflow-auto py-[26px] px-9">
        <div class="max-w-[820px] flex flex-col gap-3">
            <div class="flex flex-col gap-1">
                <h2 class="m-0 text-[20px] font-bold tracking-[-0.01em] text-[#1F1F1E]">Plugins</h2>
                <p class="m-0 text-[13px] text-[#6B6A66]">
                    Override global plugin availability and configure project-specific settings for {{ project.name }}.
                </p>
            </div>

            <div
                v-if="error"
                data-testid="project-plugins-error"
                class="px-3 py-2 rounded-[8px] border border-[#E5C5C3] bg-[#FEF3F2] text-[#B42318] text-[12.5px]"
            >
                {{ error }}
            </div>

            <div v-if="isLoading" class="text-[#9A9893] text-[13px] pt-2">Loading…</div>

            <div v-else class="flex flex-col pt-1">
                <div
                    v-if="plugins.length === 0"
                    class="border border-dashed border-[#E2E0DA] rounded-[10px] py-8 px-6 text-center text-[#9A9893] text-[13px]"
                >
                    No plugins installed. Add or enable plugins in App › Plugins.
                </div>

                <div
                    v-for="plugin in plugins"
                    :key="plugin.slug"
                    :data-project-plugin="plugin.slug"
                    class="flex flex-col border-b border-[#F0EEEA]"
                >
                    <div class="flex items-center gap-3.5 py-3.5">
                        <span
                            class="flex-none w-[34px] h-[34px] rounded-[9px] inline-flex items-center justify-center bg-[#F2F1EE] text-[#3D3C39] font-extrabold text-[14px]"
                        >
                            {{ tileLetter(plugin.name) }}
                        </span>
                        <span class="flex-1 min-w-0 flex flex-col gap-0.5">
                            <span class="flex items-center gap-2">
                                <strong class="text-[14px] font-semibold text-[#1F1F1E]">{{ plugin.name }}</strong>
                                <span v-if="plugin.version" class="font-mono text-[11.5px] text-[#9A9893]">
                                    v{{ plugin.version }}
                                </span>
                                <span
                                    :data-testid="`plugin-badge-${plugin.slug}`"
                                    :class="[
                                        'text-[11px] px-1.5 py-0.5 rounded-[5px]',
                                        isCustom(plugin)
                                            ? 'bg-[#FFF1E3] text-[#8A4A0A] font-semibold'
                                            : 'bg-[#F2F1EE] text-[#6B6A66]',
                                    ]"
                                >
                                    {{ isCustom(plugin) ? 'Custom' : 'Global' }}
                                </span>
                            </span>
                            <span v-if="plugin.description" class="text-[12.5px] text-[#6B6A66]">
                                {{ plugin.description }}
                            </span>
                        </span>

                        <button
                            v-if="isCustom(plugin)"
                            type="button"
                            :data-testid="`reset-plugin-${plugin.slug}`"
                            :disabled="pending[plugin.slug]"
                            class="p-0 border-0 bg-transparent text-[#6B6A66] text-[12px] underline underline-offset-3 cursor-pointer disabled:opacity-45"
                            @click="reset(plugin)"
                        >
                            Reset
                        </button>

                        <span
                            :class="[
                                'flex-none text-[12.5px]',
                                plugin.effective_enabled ? 'text-[#237A2F] font-semibold' : 'text-[#9A9893]',
                            ]"
                        >
                            {{ plugin.effective_enabled ? 'On' : 'Off' }}
                        </span>

                        <button
                            type="button"
                            role="switch"
                            :aria-checked="plugin.effective_enabled"
                            :aria-label="`Use ${plugin.name} in this project`"
                            :disabled="pending[plugin.slug]"
                            :class="[
                                'relative flex-none w-9 h-5 rounded-full border-0 transition-colors duration-150 cursor-pointer disabled:opacity-50',
                                plugin.effective_enabled ? 'bg-[#1F1F1E]' : 'bg-[#D6D4CE]',
                            ]"
                            @click="toggle(plugin)"
                        >
                            <span
                                :class="[
                                    'absolute top-[2px] w-4 h-4 rounded-full bg-white shadow-xs transition-[left] duration-150',
                                    plugin.effective_enabled ? 'left-[18px]' : 'left-[2px]',
                                ]"
                            />
                        </button>
                    </div>

                    <div
                        v-if="plugin.effective_enabled && plugin.config_schema.length > 0"
                        :data-testid="`plugin-config-${plugin.slug}`"
                        class="flex flex-col ml-12 mb-3.5 px-4 py-1 rounded-[10px] bg-[#FAFAF8]"
                    >
                        <div
                            v-for="(field, idx) in plugin.config_schema"
                            :key="field.key"
                            :class="[
                                'flex items-center gap-4 py-2.5',
                                idx < plugin.config_schema.length - 1 ? 'border-b border-[#EEECE7]' : '',
                            ]"
                        >
                            <span class="flex-1 flex flex-col gap-0.5">
                                <span class="text-[13px] font-semibold text-[#1F1F1E]">{{ field.label }}</span>
                                <span v-if="field.description" class="text-[12px] text-[#6B6A66]">
                                    {{ field.description }}
                                </span>
                            </span>

                            <input
                                v-if="field.type === 'string'"
                                type="text"
                                :aria-label="field.label"
                                :placeholder="field.placeholder ?? ''"
                                :value="String(fieldValue(plugin, field))"
                                :data-testid="`plugin-config-input-${plugin.slug}-${field.key}`"
                                class="w-[140px] h-8 px-2.5 border border-[#E2E0DA] rounded-[8px] bg-white text-[#1F1F1E] font-mono text-[12.5px] focus:outline-[#1F1F1E]"
                                @input="setFieldValue(plugin, field, ($event.target as HTMLInputElement).value)"
                            >

                            <button
                                v-else-if="field.type === 'boolean'"
                                type="button"
                                role="switch"
                                :aria-checked="Boolean(fieldValue(plugin, field))"
                                :aria-label="field.label"
                                :data-testid="`plugin-config-switch-${plugin.slug}-${field.key}`"
                                :class="[
                                    'relative flex-none w-9 h-5 rounded-full border-0 transition-colors duration-150 cursor-pointer',
                                    fieldValue(plugin, field) ? 'bg-[#1F1F1E]' : 'bg-[#D6D4CE]',
                                ]"
                                @click="setFieldValue(plugin, field, !Boolean(fieldValue(plugin, field)))"
                            >
                                <span
                                    :class="[
                                        'absolute top-[2px] w-4 h-4 rounded-full bg-white shadow-xs transition-[left] duration-150',
                                        fieldValue(plugin, field) ? 'left-[18px]' : 'left-[2px]',
                                    ]"
                                />
                            </button>
                        </div>
                    </div>
                </div>

                <span class="mt-3.5 text-[12px] text-[#9A9893]">
                    Plugins come from App › Plugins. Turn one off here to hide its tools from agents in this project only.
                </span>
            </div>
        </div>
    </div>
</template>
