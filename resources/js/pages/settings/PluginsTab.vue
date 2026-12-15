<script setup lang="ts">
import { computed, ref } from 'vue'
import { useGlobalPlugins, type GlobalPluginItem } from '@/queries/pluginsQuery'

const { plugins, isLoading, togglePlugin, registerPlugin, uninstallPlugin } = useGlobalPlugins()

const error = ref('')
const pending = ref<Record<string, boolean>>({})
const showAddForm = ref(false)
const customPath = ref('')
const adding = ref(false)

const builtinPlugins = computed(() => plugins.value.filter(p => p.source !== 'custom'))
const customPlugins = computed(() => plugins.value.filter(p => p.source === 'custom'))

function tileLetter(name: string): string {
    return (name.trim()[0] ?? 'P').toUpperCase()
}

async function toggle(plugin: GlobalPluginItem) {
    if (pending.value[plugin.slug]) return
    const next = !plugin.active
    error.value = ''
    pending.value = { ...pending.value, [plugin.slug]: true }
    try {
        await togglePlugin.mutateAsync({ slug: plugin.slug, active: next })
    } catch (err) {
        error.value =
            err instanceof Error
                ? err.message
                : `Could not ${next ? 'activate' : 'deactivate'} ${plugin.name}. Please try again.`
    } finally {
        pending.value = { ...pending.value, [plugin.slug]: false }
    }
}

async function submitCustomPlugin() {
    const trimmed = customPath.value.trim()
    if (!trimmed || adding.value) return
    error.value = ''
    adding.value = true
    try {
        await registerPlugin.mutateAsync(trimmed)
        customPath.value = ''
        showAddForm.value = false
    } catch (err) {
        error.value = err instanceof Error ? err.message : 'Could not register custom plugin.'
    } finally {
        adding.value = false
    }
}

async function removeCustomPlugin(plugin: GlobalPluginItem) {
    if (pending.value[plugin.slug]) return
    error.value = ''
    pending.value = { ...pending.value, [plugin.slug]: true }
    try {
        await uninstallPlugin.mutateAsync(plugin.slug)
    } catch (err) {
        error.value = err instanceof Error ? err.message : `Could not uninstall ${plugin.name}.`
    } finally {
        pending.value = { ...pending.value, [plugin.slug]: false }
    }
}

function cancelAddForm() {
    showAddForm.value = false
    customPath.value = ''
    error.value = ''
}
</script>

<template>
    <div class="flex-1 min-w-0 overflow-auto py-[26px] px-9">
        <div class="max-w-[760px] flex flex-col gap-[22px]">
            <div class="flex flex-col gap-1">
                <h2 class="m-0 text-[20px] font-bold tracking-[-0.01em] text-[#1F1F1E]">Plugins</h2>
                <p class="m-0 text-[13px] text-[#6B6A66]">
                    Found in the
                    <span class="font-mono text-[#3D3C39]">plugins/</span>
                    folder. Turning one on adds its tools for agents right away — no restart.
                </p>
            </div>

            <div
                v-if="error"
                data-testid="plugins-error"
                class="px-3 py-2 rounded-[8px] border border-[#E5C5C3] bg-[#FEF3F2] text-[#B42318] text-[12.5px]"
            >
                {{ error }}
            </div>

            <div v-if="isLoading" class="text-[#9A9893] text-[13px]">Loading…</div>

            <template v-else>
                <div
                    v-if="builtinPlugins.length === 0 && customPlugins.length === 0"
                    class="border border-dashed border-[#E2E0DA] rounded-[10px] py-8 px-6 text-center text-[#9A9893] text-[13px] leading-[1.6]"
                >
                    No plugins discovered.<br>
                    Drop a folder with a <code class="font-mono text-[#3D3C39]">provider.py</code> into
                    <code class="font-mono text-[#3D3C39]">plugins/</code> or register a custom plugin below.
                </div>

                <div v-if="builtinPlugins.length > 0" class="flex flex-col">
                    <div
                        v-for="plugin in builtinPlugins"
                        :key="plugin.slug"
                        :data-plugin="plugin.slug"
                        class="flex items-center gap-3.5 py-3.5 border-b border-[#F0EEEA]"
                    >
                        <span
                            class="flex-none w-[34px] h-[34px] rounded-[9px] inline-flex items-center justify-center bg-[#F2F1EE] text-[#3D3C39] font-extrabold text-[14px]"
                        >
                            {{ tileLetter(plugin.name) }}
                        </span>
                        <span class="flex-1 min-w-0 flex flex-col gap-0.5">
                            <span class="flex items-baseline gap-2">
                                <strong class="text-[14px] font-semibold text-[#1F1F1E]">{{ plugin.name }}</strong>
                                <span v-if="plugin.version" class="font-mono text-[11.5px] text-[#9A9893]">
                                    v{{ plugin.version }}
                                </span>
                            </span>
                            <span v-if="plugin.description" class="text-[12.5px] text-[#6B6A66]">
                                {{ plugin.description }}
                            </span>
                        </span>
                        <span
                            :class="[
                                'flex-none text-[12.5px]',
                                plugin.active ? 'text-[#237A2F] font-semibold' : 'text-[#9A9893]',
                            ]"
                        >
                            {{ plugin.active ? 'On' : 'Off' }}
                        </span>
                        <button
                            type="button"
                            role="switch"
                            :aria-checked="plugin.active"
                            :aria-label="`Turn on ${plugin.name}`"
                            :disabled="pending[plugin.slug]"
                            :class="[
                                'relative flex-none w-9 h-5 rounded-full border-0 transition-colors duration-150 cursor-pointer disabled:opacity-50',
                                plugin.active ? 'bg-[#1F1F1E]' : 'bg-[#D6D4CE]',
                            ]"
                            @click="toggle(plugin)"
                        >
                            <span
                                :class="[
                                    'absolute top-[2px] w-4 h-4 rounded-full bg-white shadow-xs transition-[left] duration-150',
                                    plugin.active ? 'left-[18px]' : 'left-[2px]',
                                ]"
                            />
                        </button>
                    </div>
                </div>

                <section class="flex flex-col gap-2.5 pt-2">
                    <div class="flex items-center justify-between">
                        <h3 class="m-0 text-[12px] font-semibold tracking-[0.05em] uppercase text-[#6B6A66]">
                            Custom plugins
                        </h3>
                        <button
                            v-if="!showAddForm"
                            type="button"
                            data-testid="add-custom-plugin-btn"
                            class="h-8 px-3 border border-dashed border-[#D6D4CE] rounded-[8px] bg-transparent text-[#3D3C39] text-[12.5px] cursor-pointer hover:bg-[#FAFAF8]"
                            @click="showAddForm = true"
                        >
                            + Add custom plugin
                        </button>
                    </div>

                    <form
                        v-if="showAddForm"
                        data-testid="add-custom-plugin-form"
                        class="flex items-center gap-2 p-3 rounded-[10px] bg-[#FAFAF8] border border-[#EEECE7]"
                        @submit.prevent="submitCustomPlugin"
                    >
                        <input
                            v-model="customPath"
                            type="text"
                            data-testid="custom-plugin-path-input"
                            placeholder="/path/to/plugin-folder"
                            aria-label="Custom plugin path"
                            class="flex-1 h-8 px-2.5 border border-[#E2E0DA] rounded-[8px] bg-white text-[#1F1F1E] font-mono text-[12.5px] focus:outline-[#1F1F1E]"
                        >
                        <button
                            type="button"
                            class="h-8 px-3 border border-[#E2E0DA] rounded-[8px] bg-white text-[#3D3C39] text-[12.5px] cursor-pointer hover:bg-[#FAFAF8]"
                            @click="cancelAddForm"
                        >
                            Cancel
                        </button>
                        <button
                            type="submit"
                            data-testid="submit-custom-plugin-btn"
                            :disabled="adding || !customPath.trim()"
                            class="h-8 px-3.5 border-0 rounded-[8px] bg-[#1F1F1E] text-white text-[12.5px] font-semibold cursor-pointer hover:opacity-90 disabled:opacity-45"
                        >
                            {{ adding ? 'Adding…' : 'Add plugin' }}
                        </button>
                    </form>

                    <div v-if="customPlugins.length > 0" class="flex flex-col">
                        <div
                            v-for="plugin in customPlugins"
                            :key="plugin.slug"
                            :data-plugin="plugin.slug"
                            class="flex items-center gap-3.5 py-3.5 border-b border-[#F0EEEA]"
                        >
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
                                    <span class="text-[11px] px-1.5 py-0.5 rounded-[5px] bg-[#FFF1E3] text-[#8A4A0A] font-semibold">
                                        Custom
                                    </span>
                                </span>
                                <span v-if="plugin.description" class="text-[12.5px] text-[#6B6A66]">
                                    {{ plugin.description }}
                                </span>
                                <span v-if="plugin.path" class="font-mono text-[11.5px] text-[#9A9893] truncate">
                                    {{ plugin.path }}
                                </span>
                            </span>
                            <button
                                type="button"
                                :data-testid="`uninstall-plugin-${plugin.slug}`"
                                :disabled="pending[plugin.slug]"
                                class="p-0 border-0 bg-transparent text-[#B42318] text-[12px] underline underline-offset-3 cursor-pointer disabled:opacity-45"
                                @click="removeCustomPlugin(plugin)"
                            >
                                Uninstall
                            </button>
                            <span
                                :class="[
                                    'flex-none text-[12.5px]',
                                    plugin.active ? 'text-[#237A2F] font-semibold' : 'text-[#9A9893]',
                                ]"
                            >
                                {{ plugin.active ? 'On' : 'Off' }}
                            </span>
                            <button
                                type="button"
                                role="switch"
                                :aria-checked="plugin.active"
                                :aria-label="`Turn on ${plugin.name}`"
                                :disabled="pending[plugin.slug]"
                                :class="[
                                    'relative flex-none w-9 h-5 rounded-full border-0 transition-colors duration-150 cursor-pointer disabled:opacity-50',
                                    plugin.active ? 'bg-[#1F1F1E]' : 'bg-[#D6D4CE]',
                                ]"
                                @click="toggle(plugin)"
                            >
                                <span
                                    :class="[
                                        'absolute top-[2px] w-4 h-4 rounded-full bg-white shadow-xs transition-[left] duration-150',
                                        plugin.active ? 'left-[18px]' : 'left-[2px]',
                                    ]"
                                />
                            </button>
                        </div>
                    </div>
                </section>
            </template>
        </div>
    </div>
</template>
