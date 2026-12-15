import { router } from '@inertiajs/vue3'
import { useQueryCache } from '@pinia/colada'
import { defineStore, storeToRefs } from 'pinia'
import { computed, ref } from 'vue'
import { GLOBAL_SETTINGS_QUERY_KEY, updateGlobalSettings } from '@/queries/globalSettingsQuery'
import { useAppLayoutStore } from '@/stores/appLayoutStore'
import type { SaveState } from '@/stores/editorSettingsStore'

export const MIN_AGENTS = 1
export const MAX_AGENTS = 100

export const clampMaxAgents = (value: number) =>
    Math.min(MAX_AGENTS, Math.max(MIN_AGENTS, Math.round(value) || MIN_AGENTS))

export const useAgentSettingsStore = defineStore('agentSettings', () => {
    const { maxAgentsPerProject } = storeToRefs(useAppLayoutStore())
    const queryCache = useQueryCache()
    const draft = ref<number | null>(null)
    const saveState = ref<SaveState>('idle')
    const error = ref('')

    const maxAgents = computed(() => draft.value ?? maxAgentsPerProject.value)
    const dirty = computed(() => draft.value !== null && draft.value !== maxAgentsPerProject.value)

    function setMaxAgents(value: number) {
        draft.value = clampMaxAgents(value)
    }

    async function save() {
        if (!dirty.value) return
        saveState.value = 'saving'
        error.value = ''
        try {
            const data = await updateGlobalSettings({
                max_agents_per_project: maxAgents.value,
            })
            maxAgentsPerProject.value = data.max_agents_per_project ?? maxAgents.value
            draft.value = null
            saveState.value = 'saved'
            await queryCache.invalidateQueries({ key: GLOBAL_SETTINGS_QUERY_KEY })
            router.reload({ only: ['global_settings'] })
        } catch (e) {
            error.value = e instanceof Error ? e.message : 'Could not save the agent limit'
            saveState.value = 'error'
        }
    }

    function discard() {
        draft.value = null
        saveState.value = 'idle'
        error.value = ''
    }

    return { maxAgents, dirty, saveState, error, setMaxAgents, save, discard }
})
