import { onBeforeUnmount, onMounted } from 'vue'
import { useSettingsFormStore, type SettingsFormHandle } from '@/stores/settingsFormStore'

export function useSettingsForm(handle: SettingsFormHandle) {
    const formStore = useSettingsFormStore()
    let unregister: (() => void) | null = null

    onMounted(() => {
        unregister = formStore.register(handle)
    })

    onBeforeUnmount(() => {
        unregister?.()
    })
}
