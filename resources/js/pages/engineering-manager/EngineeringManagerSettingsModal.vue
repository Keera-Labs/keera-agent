<script setup lang="ts">
import { usePage } from '@inertiajs/vue3'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useEngineeringManager } from '@/queries/engineeringManagerQuery'
import { useAppLayoutStore } from '@/stores/appLayoutStore'
import { useToastStore } from '@/stores/toastStore'
import { FALLBACK_PROVIDERS, modelsForProvider, type AIProvider, type GlobalSettings } from '@/types/provider'

const emit = defineEmits<{ close: [] }>()

const page = usePage<{ global_settings?: GlobalSettings }>()
const layout = useAppLayoutStore()
const toast = useToastStore()
const { engineeringManager, update } = useEngineeringManager()

const providers = computed<AIProvider[]>(() => {
    const list = page.props.global_settings?.providers
    return list && list.length > 0 ? list : FALLBACK_PROVIDERS
})

const workingDirectory = ref('')
const systemPrompt = ref('')
const provider = ref('claude')
const model = ref('')
const thinkingLevel = ref<string>('')
const skipPermissions = ref(true)
const createDirectory = ref(true)
const errorMessage = ref<string | null>(null)
const saving = ref(false)
const initialized = ref(false)

watch(
    engineeringManager,
    em => {
        if (!em || initialized.value) return
        workingDirectory.value = em.working_directory
        systemPrompt.value = em.system_prompt
        provider.value = em.provider
        model.value = em.model
        thinkingLevel.value = em.thinking_level ?? ''
        skipPermissions.value = em.dangerously_skip_permissions
        initialized.value = true
    },
    { immediate: true },
)

const availableModels = computed(() => modelsForProvider(providers.value, provider.value))
const availableThinkingLevels = computed(
    () => providers.value.find(p => p.slug === provider.value)?.thinking_levels ?? [],
)

watch(provider, slug => {
    const models = modelsForProvider(providers.value, slug)
    if (models.length > 0 && !models.includes(model.value)) {
        model.value = models[0]
    }
    const levels = providers.value.find(p => p.slug === slug)?.thinking_levels ?? []
    if (thinkingLevel.value && !levels.includes(thinkingLevel.value)) {
        thinkingLevel.value = ''
    }
})

async function save() {
    errorMessage.value = null
    const trimmedDir = workingDirectory.value.trim()
    if (!trimmedDir) {
        errorMessage.value = 'Working directory is required.'
        return
    }

    const previous = engineeringManager.value
    const requiresReconnect = Boolean(
        previous && (
            previous.working_directory !== trimmedDir
            || previous.system_prompt !== systemPrompt.value
            || previous.provider !== provider.value
            || previous.model !== model.value
            || (previous.thinking_level ?? '') !== thinkingLevel.value
            || previous.dangerously_skip_permissions !== skipPermissions.value
        ),
    )

    saving.value = true
    try {
        await update.mutateAsync({
            working_directory: trimmedDir,
            system_prompt: systemPrompt.value,
            provider: provider.value,
            model: model.value,
            thinking_level: thinkingLevel.value || null,
            dangerously_skip_permissions: skipPermissions.value,
            create_directory: createDirectory.value,
        })
        if (requiresReconnect) {
            layout.disposeEmSession()
        }
        toast.show('Engineering Manager settings saved')
        emit('close')
    } catch (err) {
        errorMessage.value = err instanceof Error ? err.message : 'Failed to save settings.'
    } finally {
        saving.value = false
    }
}

function onKeyDown(e: KeyboardEvent) {
    if (e.key === 'Escape') emit('close')
}

onMounted(() => window.addEventListener('keydown', onKeyDown))
onBeforeUnmount(() => window.removeEventListener('keydown', onKeyDown))
</script>

<template>
    <Teleport to="body">
        <div
            class="fixed inset-0 bg-black/50 flex items-center justify-center z-[100] p-4"
            data-testid="modal-backdrop"
            @click.self="emit('close')"
        >
            <div
                role="dialog"
                aria-modal="true"
                aria-label="Engineering Manager settings"
                class="bg-modal border border-stroke rounded-xl p-6 w-full max-w-xl max-h-[90vh] overflow-y-auto shadow-[0_16px_48px_rgba(0,0,0,0.2)]"
            >
                <form data-testid="engineering-manager-settings-form" class="flex flex-col gap-4" @submit.prevent="save">
            <div class="flex items-start justify-between gap-3">
                <div>
                    <h2 class="text-ui-16 font-semibold text-zinc-900">Engineering Manager Settings</h2>
                    <p class="mt-0.5 text-ui-12 text-zinc-500">
                        Configure the global agent's working directory, provider, and custom instructions.
                    </p>
                </div>
            </div>

            <div v-if="errorMessage" data-testid="em-settings-error" class="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-ui-12 text-red-700">
                {{ errorMessage }}
            </div>

            <div class="flex flex-col gap-1.5">
                <label for="em-directory" class="text-ui-12 font-medium text-zinc-700">Working directory</label>
                <input
                    id="em-directory"
                    v-model="workingDirectory"
                    name="working_directory"
                    type="text"
                    placeholder="~/keera-engineering-manager"
                    class="h-9 rounded-lg border border-stroke bg-white px-3 text-ui-13 text-zinc-900 outline-none focus:border-zinc-400"
                >
                <p class="text-ui-11 text-zinc-500">
                    Folder where the Engineering Manager runs and stores memories, progress logs, and status notes.
                </p>
                <label class="mt-1 inline-flex items-center gap-2 text-ui-12 text-zinc-600 cursor-pointer">
                    <input v-model="createDirectory" type="checkbox" class="rounded border-zinc-300">
                    <span>Create directory automatically if it does not exist</span>
                </label>
            </div>

            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div class="flex flex-col gap-1.5">
                    <label for="em-provider" class="text-ui-12 font-medium text-zinc-700">Provider</label>
                    <select
                        id="em-provider"
                        v-model="provider"
                        name="provider"
                        class="h-9 rounded-lg border border-stroke bg-white px-2.5 text-ui-13 text-zinc-900 outline-none focus:border-zinc-400"
                    >
                        <option v-for="item in providers" :key="item.slug" :value="item.slug">
                            {{ item.name }}
                        </option>
                    </select>
                </div>

                <div class="flex flex-col gap-1.5">
                    <label for="em-model" class="text-ui-12 font-medium text-zinc-700">Model</label>
                    <select
                        id="em-model"
                        v-model="model"
                        name="model"
                        class="h-9 rounded-lg border border-stroke bg-white px-2.5 text-ui-13 text-zinc-900 outline-none focus:border-zinc-400"
                    >
                        <option v-for="m in availableModels" :key="m" :value="m">
                            {{ m }}
                        </option>
                    </select>
                </div>
            </div>

            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 items-center">
                <div v-if="availableThinkingLevels.length > 0" class="flex flex-col gap-1.5">
                    <label for="em-thinking" class="text-ui-12 font-medium text-zinc-700">Thinking level</label>
                    <select
                        id="em-thinking"
                        v-model="thinkingLevel"
                        name="thinking_level"
                        class="h-9 rounded-lg border border-stroke bg-white px-2.5 text-ui-13 text-zinc-900 outline-none focus:border-zinc-400"
                    >
                        <option value="">Default</option>
                        <option v-for="level in availableThinkingLevels" :key="level" :value="level">
                            {{ level }}
                        </option>
                    </select>
                </div>

                <label class="inline-flex items-center gap-2 text-ui-12 text-zinc-700 cursor-pointer pt-4 sm:pt-5">
                    <input v-model="skipPermissions" name="dangerously_skip_permissions" type="checkbox" class="rounded border-zinc-300">
                    <span>Auto-approve tool permissions</span>
                </label>
            </div>

            <div class="flex flex-col gap-1.5">
                <label for="em-instructions" class="text-ui-12 font-medium text-zinc-700">Custom instructions</label>
                <textarea
                    id="em-instructions"
                    v-model="systemPrompt"
                    name="system_prompt"
                    rows="7"
                    placeholder="Instructions for how the Engineering Manager should maintain memories, track progress, and coordinate projects..."
                    class="rounded-lg border border-stroke bg-white p-3 text-ui-13 text-zinc-900 outline-none focus:border-zinc-400 font-mono leading-relaxed resize-y"
                />
            </div>

            <div class="flex items-center justify-end gap-2 pt-2 border-t border-stroke">
                <button
                    type="button"
                    class="h-9 px-3.5 rounded-lg border border-stroke bg-white text-ui-13 font-medium text-zinc-700 cursor-pointer hover:bg-zinc-50"
                    @click="emit('close')"
                >
                    Cancel
                </button>
                <button
                    type="submit"
                    data-testid="save-engineering-manager"
                    :disabled="saving"
                    class="h-9 px-4 rounded-lg border-0 bg-zinc-900 text-ui-13 font-medium text-white cursor-pointer hover:bg-zinc-800 disabled:opacity-50"
                >
                    {{ saving ? 'Saving…' : 'Save settings' }}
                </button>
            </div>
                </form>
            </div>
        </div>
    </Teleport>
</template>
