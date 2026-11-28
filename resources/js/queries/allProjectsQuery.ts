import { useHttp } from "@inertiajs/vue3"
import { useQuery } from "@pinia/colada"
import { computed, type MaybeRefOrGetter } from "vue"
import type { Project } from "@/types/type"
import { failWith } from "@/utils/http"

// Matches PROJECTS_PER_PAGE_MAX in app/controllers/project_controller.py —
// the API clamps per_page to this value regardless, so a single request
// only ever returns a page's worth. Page through until a short page tells
// us we've reached the end.
const PAGE_SIZE = 10

async function fetchAllProjects(): Promise<Project[]> {
    const all: Project[] = []
    let page = 1
    while (true) {
        const batch = await useHttp<Record<string, never>, Project[]>()
            .get(`/api/projects?per_page=${PAGE_SIZE}&page=${page}&include_hidden=1`)
            .catch(failWith("Failed to fetch projects"))
        all.push(...batch)
        if (batch.length < PAGE_SIZE) break
        page++
    }
    return all
}

// Full, unpaginated project list, hidden projects included — for surfaces
// like the Cmd+P search palette that must be able to reach every project,
// unlike the sidebar's capped recent-projects list.
export default function useAllProjects(enabled: MaybeRefOrGetter<boolean>) {
    const query = useQuery({
        key: ["projects", "all"],
        query: fetchAllProjects,
        enabled,
        staleTime: 1000 * 30,
    })
    return computed(() => query.data.value ?? [])
}
