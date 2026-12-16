import { getActivePinia } from 'pinia'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useEditorSettingsStore, type ThemePreference } from '@/stores/editorSettingsStore'

export type ResolvedTheme = 'light' | 'dark'

const DARK_MEDIA_QUERY = '(prefers-color-scheme: dark)'

export function useResolvedTheme() {
    const editorSettings = getActivePinia() ? useEditorSettingsStore() : null

    const systemDark = ref(false)
    const documentDark = ref(false)

    let mediaQuery: MediaQueryList | null = null
    let observer: MutationObserver | null = null

    function updateMedia(event?: MediaQueryListEvent) {
        systemDark.value = event ? event.matches : Boolean(mediaQuery?.matches)
    }

    function updateDocumentClass() {
        if (typeof document === 'undefined') return
        documentDark.value = document.documentElement.classList.contains('dark')
    }

    onMounted(() => {
        if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
            mediaQuery = window.matchMedia(DARK_MEDIA_QUERY)
            updateMedia()
            mediaQuery.addEventListener('change', updateMedia)
        }
        if (typeof document !== 'undefined') {
            updateDocumentClass()
            if (typeof MutationObserver !== 'undefined') {
                observer = new MutationObserver(updateDocumentClass)
                observer.observe(document.documentElement, {
                    attributes: true,
                    attributeFilter: ['class'],
                })
            }
        }
    })

    onBeforeUnmount(() => {
        mediaQuery?.removeEventListener('change', updateMedia)
        observer?.disconnect()
    })

    const preference = computed<ThemePreference>(() => editorSettings?.saved.theme ?? 'system')

    const resolvedTheme = computed<ResolvedTheme>(() => {
        if (preference.value === 'dark') return 'dark'
        if (preference.value === 'light') return 'light'
        return documentDark.value || systemDark.value ? 'dark' : 'light'
    })

    const isDark = computed(() => resolvedTheme.value === 'dark')

    return { preference, resolvedTheme, isDark }
}
