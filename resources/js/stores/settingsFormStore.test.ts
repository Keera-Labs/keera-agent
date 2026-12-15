import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import { useSettingsFormStore } from './settingsFormStore'

describe('useSettingsFormStore', () => {
    beforeEach(() => {
        setActivePinia(createPinia())
    })

    it('tracks dirty state across registered handles and saves only dirty forms', async () => {
        const store = useSettingsFormStore()
        const firstDirty = ref(false)
        const secondDirty = ref(true)
        const saveFirst = vi.fn()
        const saveSecond = vi.fn()
        const discardFirst = vi.fn()
        const discardSecond = vi.fn()

        const unregisterFirst = store.register({
            id: 'first',
            dirty: () => firstDirty.value,
            save: saveFirst,
            discard: discardFirst,
        })
        store.register({
            id: 'second',
            dirty: () => secondDirty.value,
            save: saveSecond,
            discard: discardSecond,
        })

        expect(store.dirty).toBe(true)

        await store.saveAll()
        expect(saveFirst).not.toHaveBeenCalled()
        expect(saveSecond).toHaveBeenCalledTimes(1)

        store.discardAll()
        expect(discardFirst).toHaveBeenCalledTimes(1)
        expect(discardSecond).toHaveBeenCalledTimes(1)

        unregisterFirst()
        secondDirty.value = false
        expect(store.dirty).toBe(false)
    })

    it('surfaces errors from registered handles', () => {
        const store = useSettingsFormStore()
        store.register({
            id: 'broken',
            dirty: () => true,
            saveState: () => 'error',
            error: () => 'Invalid value',
            save: vi.fn(),
            discard: vi.fn(),
        })

        expect(store.saveState).toBe('error')
        expect(store.error).toBe('Invalid value')
    })
})
