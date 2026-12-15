import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

export type SettingsFormSaveState = 'idle' | 'saving' | 'saved' | 'error'

export interface SettingsFormHandle {
    id: string
    dirty: () => boolean
    saveState?: () => SettingsFormSaveState
    error?: () => string
    save: () => Promise<void> | void
    discard: () => void
}

export const useSettingsFormStore = defineStore('settingsForm', () => {
    const handles = ref<SettingsFormHandle[]>([])
    const savingBatch = ref(false)
    const batchError = ref('')

    function register(handle: SettingsFormHandle): () => void {
        handles.value = [...handles.value.filter(entry => entry.id !== handle.id), handle]
        return () => unregister(handle.id)
    }

    function unregister(id: string) {
        handles.value = handles.value.filter(entry => entry.id !== id)
    }

    const dirty = computed(() => handles.value.some(entry => entry.dirty()))

    const saveState = computed<SettingsFormSaveState>(() => {
        if (savingBatch.value) return 'saving'
        const states = handles.value.map(entry => entry.saveState?.() ?? 'idle')
        if (states.includes('saving')) return 'saving'
        if (batchError.value || states.includes('error')) return 'error'
        return 'idle'
    })

    const error = computed(() => {
        if (batchError.value) return batchError.value
        for (const entry of handles.value) {
            const msg = entry.error?.()
            if (msg) return msg
        }
        return ''
    })

    async function saveAll() {
        const dirtyHandles = handles.value.filter(entry => entry.dirty())
        if (!dirtyHandles.length) return
        savingBatch.value = true
        batchError.value = ''
        try {
            await Promise.all(dirtyHandles.map(entry => entry.save()))
        } catch (err) {
            batchError.value = err instanceof Error ? err.message : 'Failed to save changes'
        } finally {
            savingBatch.value = false
        }
    }

    function discardAll() {
        batchError.value = ''
        for (const entry of handles.value) {
            entry.discard()
        }
    }

    return {
        handles,
        dirty,
        saveState,
        error,
        register,
        unregister,
        saveAll,
        discardAll,
    }
})
