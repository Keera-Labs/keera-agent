<script setup lang="ts">
import { usePage } from '@inertiajs/vue3'
import { FolderOpen, RotateCw, Settings2, Sparkles } from '@lucide/vue'
import { computed, ref, watch } from 'vue'
import AgentStatusIndicator from '@/components/ui/AgentStatusIndicator.vue'
import { normalizeEngineeringManager, useEngineeringManager } from '@/queries/engineeringManagerQuery'
import { useAppLayoutStore } from '@/stores/appLayoutStore'
import { useToastStore } from '@/stores/toastStore'

const page = usePage<{ engineering_manager?: Record<string, unknown> }>()
const layout = useAppLayoutStore()
const toast = useToastStore()
const { engineeringManager, restart } = useEngineeringManager()

const current = computed(() => {
    if (engineeringManager.value) return engineeringManager.value
    if (page.props.engineering_manager) return normalizeEngineeringManager(page.props.engineering_manager)
    return null
})

const terminalSlot = ref<HTMLElement | null>(null)
const restarting = ref(false)

watch(
    [
        terminalSlot,
        () => current.value?.working_directory,
        () => current.value?.system_prompt,
        () => current.value?.provider,
        () => current.value?.model,
        () => current.value?.thinking_level,
        () => current.value?.dangerously_skip_permissions,
    ],
    ([slot], _prev, onCleanup) => {
        if (!slot) return
        layout.showEmTerminal(slot)
        onCleanup(() => layout.parkEmTerminal())
    },
    { flush: 'post', immediate: true },
)

async function handleRestart() {
    restarting.value = true
    try {
        await restart.mutateAsync()
        layout.disposeEmSession()
        if (terminalSlot.value) {
            layout.showEmTerminal(terminalSlot.value)
        }
        toast.show('Engineering Manager restarted')
    } finally {
        restarting.value = false
    }
}
</script>

<template>
    <div data-testid="engineering-manager-page" class="flex-1 flex flex-col overflow-hidden bg-white">
        <div class="min-h-[72px] shrink-0 flex items-center justify-between gap-3 px-4 py-3 border-b border-stroke bg-white">
            <div class="flex items-center gap-3 min-w-0">
                <div class="w-10 h-10 rounded-lg shrink-0 flex items-center justify-center bg-indigo-600 text-white">
                    <Sparkles :size="18" />
                </div>

                <div class="min-w-0 flex flex-col justify-center gap-0.5">
                    <div class="flex items-center gap-2">
                        <span class="text-zinc-900 text-ui-17 font-semibold truncate">
                            {{ current?.name ?? 'Engineering Manager' }}
                        </span>
                        <span class="text-ui-11 font-semibold py-0.5 px-2 rounded-md tracking-[0.08em] border bg-indigo-50 border-indigo-200 text-indigo-700 shrink-0">
                            GLOBAL
                        </span>
                        <AgentStatusIndicator v-if="current" :status="current.status" :size="14" />
                    </div>
                    <div class="flex items-center gap-2 text-ui-12 text-zinc-500 truncate">
                        <span v-if="current" data-testid="em-model-summary" class="truncate">
                            {{ current.provider }} · {{ current.model }}
                        </span>
                        <span v-if="current?.working_directory" class="text-zinc-300">•</span>
                        <span
                            v-if="current?.working_directory"
                            data-testid="em-working-directory"
                            class="inline-flex items-center gap-1 truncate font-mono text-ui-11 text-zinc-500"
                            :title="current.working_directory"
                        >
                            <FolderOpen :size="12" class="shrink-0" />
                            <span class="truncate">{{ current.working_directory }}</span>
                        </span>
                    </div>
                </div>
            </div>

            <div class="flex items-center gap-2 shrink-0">
                <button
                    type="button"
                    data-testid="em-restart-button"
                    :disabled="restarting"
                    class="inline-flex items-center gap-1.5 h-8 px-3 rounded-lg border border-stroke bg-white text-ui-12 font-medium text-zinc-700 cursor-pointer hover:bg-zinc-50 disabled:opacity-50"
                    @click="handleRestart"
                >
                    <RotateCw :size="13" :class="restarting && 'animate-spin'" />
                    <span>Restart</span>
                </button>
                <button
                    type="button"
                    data-testid="em-configure-button"
                    class="inline-flex items-center gap-1.5 h-8 px-3 rounded-lg border border-stroke bg-white text-ui-12 font-medium text-zinc-700 cursor-pointer hover:bg-zinc-50"
                    @click="layout.showEngineeringManagerSettings = true"
                >
                    <Settings2 :size="13" />
                    <span>Configure</span>
                </button>
            </div>
        </div>

        <div
            ref="terminalSlot"
            data-testid="engineering-manager-terminal"
            class="flex-1 relative overflow-hidden bg-white terminal-host"
        />
    </div>
</template>
