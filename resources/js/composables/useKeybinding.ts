import { getActivePinia } from 'pinia'
import { getCurrentScope, onScopeDispose } from 'vue'
import {
    DEFAULT_KEYBINDING_BY_ID,
    matchesKeybinding,
    type KeybindingActionId,
} from '@/keybindings/catalog'
import {
    useKeybindingsStore,
    type KeybindingRegistrationOptions,
} from '@/stores/keybindingsStore'

export function useKeybinding(
    actionId: KeybindingActionId,
    handler: (event: KeyboardEvent) => void,
    options: KeybindingRegistrationOptions = {},
): () => void {
    let unregister: () => void

    const pinia = getActivePinia()
    if (pinia) {
        const store = useKeybindingsStore(pinia)
        unregister = store.register(actionId, handler, options)
    } else {
        const preventDefault = options.preventDefault ?? true
        const listener = (event: KeyboardEvent) => {
            if (event.defaultPrevented) return
            if (options.when && !options.when()) return
            if (!matchesKeybinding(event, DEFAULT_KEYBINDING_BY_ID[actionId])) return
            if (preventDefault) event.preventDefault()
            handler(event)
        }
        window.addEventListener('keydown', listener)
        unregister = () => window.removeEventListener('keydown', listener)
    }

    if (getCurrentScope()) {
        onScopeDispose(unregister)
    }

    return unregister
}
