import { useHttp } from '@inertiajs/vue3'
import { useQuery } from '@pinia/colada'
import { computed } from 'vue'

export const SETTINGS_SUMMARY_URL = '/api/settings/summary'
export const SETTINGS_SUMMARY_QUERY_KEY = ['settings', 'summary']

export interface ProjectSettingsSummary {
    project_id: number
    slug: string
    custom_count: number
    sections: Record<string, number>
}

interface SettingsSummaryResponse {
    data: {
        projects: ProjectSettingsSummary[]
    }
}

export function useSettingsSummary() {
    const request = useHttp<Record<string, never>, SettingsSummaryResponse>()

    const query = useQuery({
        key: SETTINGS_SUMMARY_QUERY_KEY,
        query: async () => {
            const response = await request.get(SETTINGS_SUMMARY_URL)
            return response?.data?.projects ?? []
        },
        staleTime: 1000 * 30,
    })

    const projects = computed(() => query.data.value ?? [])

    const byProjectSlug = computed(() => {
        const map = new Map<string, ProjectSettingsSummary>()
        for (const entry of projects.value) {
            map.set(entry.slug, entry)
        }
        return map
    })

    const byProjectId = computed(() => {
        const map = new Map<number, ProjectSettingsSummary>()
        for (const entry of projects.value) {
            map.set(entry.project_id, entry)
        }
        return map
    })

    return {
        projects,
        byProjectSlug,
        byProjectId,
        isLoading: query.isLoading,
        refetch: query.refetch,
    }
}
