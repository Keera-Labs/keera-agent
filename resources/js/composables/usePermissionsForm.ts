import { useHttp } from '@inertiajs/vue3'
import { ref } from 'vue'
import { errorMessage, throwValidationError } from '@/utils/http'

type Permissions = { allow?: string[]; deny?: string[] }

/** Load and save an allow/deny permission pair at `url`; `save` resolves true on success. */
export function usePermissionsForm(url: string, loadError: string, saveError = 'Something went wrong') {
    const allow = ref<string[]>([])
    const deny = ref<string[]>([])
    const error = ref('')
    const fetching = ref(true)
    const saving = ref(false)

    useHttp<Record<string, never>, Permissions>()
        .get(url)
        .then(d => {
            allow.value = d.allow ?? []
            deny.value = d.deny ?? []
        })
        .catch(() => { error.value = loadError })
        .finally(() => { fetching.value = false })

    async function save(): Promise<boolean> {
        error.value = ''
        saving.value = true
        try {
            const data = await useHttp<{ allow: string[]; deny: string[] }, Permissions>({ allow: allow.value, deny: deny.value })
                .patch(url, { onError: throwValidationError })
            allow.value = data.allow ?? []
            deny.value = data.deny ?? []
            return true
        } catch (e) {
            error.value = errorMessage(e, saveError, 'Network error')
            return false
        } finally {
            saving.value = false
        }
    }

    return { allow, deny, error, fetching, saving, save }
}
