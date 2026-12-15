// @vitest-environment happy-dom
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { effectScope } from 'vue'
import { useKeybinding } from '@/composables/useKeybinding'
import { useKeybindingsStore } from '@/stores/keybindingsStore'

let cleanup: (() => void) | undefined

afterEach(() => {
    cleanup?.()
    cleanup = undefined
})

describe('keybindingsStore and useKeybinding', () => {
    it('fires registered handlers on default binding and honors overrides', () => {
        const pinia = createPinia()
        setActivePinia(pinia)
        const store = useKeybindingsStore()
        const handler = vi.fn()
        const scope = effectScope()
        scope.run(() => {
            useKeybinding('files', handler)
        })
        cleanup = () => scope.stop()

        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'p', metaKey: true, cancelable: true }))
        expect(handler).toHaveBeenCalledTimes(1)

        store.setOverrides({ files: '⌥ ⌘ O' })

        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'p', metaKey: true, cancelable: true }))
        expect(handler).toHaveBeenCalledTimes(1)

        window.dispatchEvent(
            new KeyboardEvent('keydown', { key: 'o', metaKey: true, altKey: true, cancelable: true }),
        )
        expect(handler).toHaveBeenCalledTimes(2)
    })

    it('suppresses dispatch while recording is active', () => {
        const pinia = createPinia()
        setActivePinia(pinia)
        const store = useKeybindingsStore()
        const handler = vi.fn()
        const scope = effectScope()
        scope.run(() => {
            useKeybinding('settings', handler)
        })
        cleanup = () => scope.stop()

        store.setRecording(true)
        window.dispatchEvent(new KeyboardEvent('keydown', { key: ',', metaKey: true, cancelable: true }))
        expect(handler).not.toHaveBeenCalled()

        store.setRecording(false)
        window.dispatchEvent(new KeyboardEvent('keydown', { key: ',', metaKey: true, cancelable: true }))
        expect(handler).toHaveBeenCalledTimes(1)
    })

    it('stops dispatching after the owning scope disposes', () => {
        const pinia = createPinia()
        setActivePinia(pinia)
        const handler = vi.fn()
        const scope = effectScope()
        scope.run(() => {
            useKeybinding('palette', handler)
        })
        scope.stop()

        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', metaKey: true, cancelable: true }))
        expect(handler).not.toHaveBeenCalled()
    })
})
