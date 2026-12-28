import { defineStore } from 'pinia'
import { reactive } from 'vue'

function readSaved(storageKey: string): Record<number, string> {
    try {
        const saved = JSON.parse(localStorage.getItem(storageKey) ?? '{}')
        return saved && typeof saved === 'object' ? saved : {}
    } catch {
        return {}
    }
}

export function createProjectSelectionStore(id: string, storageKey: string) {
    return defineStore(id, () => {
        const selected = reactive<Record<number, string>>(readSaved(storageKey))

        function select(projectId: number, value: string | null) {
            if (value === null) delete selected[projectId]
            else selected[projectId] = value
            try {
                localStorage.setItem(storageKey, JSON.stringify(selected))
            } catch {}
        }

        return { selected, select }
    })
}
