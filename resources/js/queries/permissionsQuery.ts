import { useHttp } from '@inertiajs/vue3'
import { useMutation, useQuery, useQueryCache } from '@pinia/colada'
import { computed, toValue, type MaybeRefOrGetter } from 'vue'
import { SETTINGS_SUMMARY_QUERY_KEY } from '@/queries/settingsSummaryQuery'

export interface PermissionsData {
    allow: string[]
    deny: string[]
    applied_to_projects?: number
}

export function scopedPermissionsKey(projectId: number | null) {
    return ['permissions', projectId ?? 'global'] as const
}

function permissionsUrl(projectId: number | null): string {
    return projectId !== null
        ? `/api/projects/${projectId}/permissions`
        : '/api/default-permissions'
}

export function useScopedPermissions(projectId: MaybeRefOrGetter<number | null>) {
    const queryCache = useQueryCache()
    const key = () => scopedPermissionsKey(toValue(projectId))
    const url = () => permissionsUrl(toValue(projectId))

    const fetchRequest = useHttp<Record<string, never>, PermissionsData>()
    const updateRequest = useHttp<{ allow: string[]; deny: string[] }, PermissionsData>({
        allow: [],
        deny: [],
    })

    const query = useQuery({
        key,
        query: async () => {
            const response = await fetchRequest.get(url())
            return {
                allow: Array.isArray(response?.allow) ? response.allow : [],
                deny: Array.isArray(response?.deny) ? response.deny : [],
            }
        },
        staleTime: 1000 * 30,
    })

    const updatePermissions = useMutation({
        mutation: async (payload: { allow: string[]; deny: string[] }) => {
            updateRequest.allow = [...payload.allow]
            updateRequest.deny = [...payload.deny]
            return updateRequest.patch(url(), {
                onError: () => {
                    throw new Error('Failed to save permissions')
                },
            })
        },
        onSuccess: async data => {
            queryCache.setQueryData(key(), {
                allow: data?.allow ?? [],
                deny: data?.deny ?? [],
            })
            await queryCache.invalidateQueries({ key: SETTINGS_SUMMARY_QUERY_KEY })
        },
    })

    return {
        permissions: computed(() => query.data.value ?? { allow: [], deny: [] }),
        isLoading: query.isLoading,
        refetch: query.refetch,
        updatePermissions,
    }
}
