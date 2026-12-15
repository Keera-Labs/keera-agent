import { useHttp } from '@inertiajs/vue3'
import { defineStore } from 'pinia'
import { onScopeDispose, ref } from 'vue'
import {
    canonicalizeOverrides,
    DEFAULT_KEYBINDING_BY_ID,
    matchesKeybinding,
    sanitizeOverrides,
    type KeybindingActionId,
} from '@/keybindings/catalog'

export interface KeybindingRegistrationOptions {
    when?: () => boolean
    preventDefault?: boolean
}

interface KeybindingEntry {
    id: number
    actionId: KeybindingActionId
    handler: (event: KeyboardEvent) => void
    when?: () => boolean
    preventDefault: boolean
}

interface KeybindingsPayload {
    data?: {
        overrides?: Record<string, string>
    }
    overrides?: Record<string, string>
}

export const useKeybindingsStore = defineStore('keybindings', () => {
    const overrides = ref<Record<string, string>>({})
    const recording = ref(false)
    const loaded = ref(false)

    let nextId = 1
    let listening = false
    const entries: KeybindingEntry[] = []

    function effectiveBinding(actionId: KeybindingActionId): string {
        return overrides.value[actionId] ?? DEFAULT_KEYBINDING_BY_ID[actionId]
    }

    function setOverrides(next: Record<string, string>) {
        overrides.value = canonicalizeOverrides(sanitizeOverrides(next))
        loaded.value = true
    }

    function setRecording(active: boolean) {
        recording.value = active
    }

    async function load() {
        try {
            if (typeof useHttp !== 'function') return
            const request = useHttp<Record<string, never>, KeybindingsPayload>()
            const response = await request.get('/api/settings/keybindings')
            const raw = response?.data?.overrides ?? response?.overrides ?? {}
            setOverrides(raw)
        } catch {
            loaded.value = true
        }
    }

    function dispatch(event: KeyboardEvent) {
        if (recording.value || event.defaultPrevented) return
        for (const entry of [...entries]) {
            if (event.defaultPrevented) return
            if (entry.when && !entry.when()) continue
            if (!matchesKeybinding(event, effectiveBinding(entry.actionId))) continue
            if (entry.preventDefault) event.preventDefault()
            entry.handler(event)
        }
    }

    function syncListener() {
        if (entries.length > 0 && !listening) {
            window.addEventListener('keydown', dispatch)
            listening = true
        } else if (entries.length === 0 && listening) {
            window.removeEventListener('keydown', dispatch)
            listening = false
        }
    }

    function register(
        actionId: KeybindingActionId,
        handler: (event: KeyboardEvent) => void,
        options: KeybindingRegistrationOptions = {},
    ): () => void {
        const entry: KeybindingEntry = {
            id: nextId++,
            actionId,
            handler,
            when: options.when,
            preventDefault: options.preventDefault ?? true,
        }
        entries.push(entry)
        syncListener()
        return () => {
            const index = entries.findIndex(item => item.id === entry.id)
            if (index >= 0) entries.splice(index, 1)
            syncListener()
        }
    }

    onScopeDispose(() => {
        entries.length = 0
        syncListener()
    })

    return {
        overrides,
        recording,
        loaded,
        effectiveBinding,
        setOverrides,
        setRecording,
        load,
        register,
    }
})
