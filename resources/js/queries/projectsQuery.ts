import { router, useHttp, usePage } from "@inertiajs/vue3"
import { useMutation, useQuery, useQueryCache } from "@pinia/colada"
import { storeToRefs } from "pinia"
import { computed } from "vue"
import type { Project } from "@/types/type"
import type { ProjectAgent } from "@/queries/agentQuery"
import { disposeProjectSessions } from "@/composables/useTerminalSessions"
import { useEditorStore } from "@/stores/editorStore"
import { useProjectStore } from "@/stores/projectStore"
import { useWorkspaceStore } from "@/stores/workspaceStore"
import { failWith, throwValidationError } from "@/utils/http"

export const PROJECTS_QUERY_KEY = ["projects"]

// Matches PROJECTS_PER_PAGE_MAX in app/controllers/project_controller.py —
// the API clamps per_page to this value regardless, so requesting more is pointless.
const SIDEBAR_PER_PAGE = 10

async function fetchProjects(workspaceId: number | null): Promise<Project[]> {
    const params = new URLSearchParams({ per_page: String(SIDEBAR_PER_PAGE) })
    if (workspaceId !== null) params.set("workspace_id", String(workspaceId))

    return useHttp<Record<string, never>, Project[]>()
        .get(`/api/projects?${params}`)
        .catch(failWith("Failed to fetch projects"))
}

export default function useProjects() {
    const queryCache = useQueryCache()
    const page = usePage<{ project?: string; projects?: Project[] }>()
    const projectStore = useProjectStore()
    const { currentWorkspaceId } = storeToRefs(useWorkspaceStore())

    const query = useQuery({
        key: () => [...PROJECTS_QUERY_KEY, currentWorkspaceId.value],
        query: () => fetchProjects(currentWorkspaceId.value),
        // Server-rendered props hold the unfiltered list, so they only seed "All Projects".
        initialData: () => (currentWorkspaceId.value === null ? page.props.projects : undefined),
        staleTime: 1000 * 30,
    })
    const projects = computed(() => query.data.value ?? [])

    function setActiveProject(slug?: string) {
        const list = projects.value
        const active = slug ? list.find(p => p.slug === slug) ?? null : list[0] ?? null
        if (slug && !active) return
        if (projectStore.activeProject?.id !== active?.id) projectStore.setActiveProject(active)
    }

    const invalidate = () => queryCache.invalidateQueries({ key: PROJECTS_QUERY_KEY })

    function handleProjectCreated(project: Project) {
        invalidate()
        router.visit(`/${project.slug}`)
    }

    const moveMutation = useMutation({
        mutation: async ({ project, workspaceId }: { project: Project; workspaceId: number | null }) => {
            return useHttp<{ workspace_id: number | null }, Project>({ workspace_id: workspaceId })
                .patch(`/api/projects/${project.id}`, { onError: throwValidationError })
                .catch(failWith("Failed to move project"))
        },
        onSuccess: invalidate,
    })

    async function handleMoveProject(project: Project, newWorkspaceId: number | null) {
        await moveMutation.mutateAsync({ project, workspaceId: newWorkspaceId })
    }

    async function handleProjectUpdated(_updated: Project) {
        await invalidate()
    }

    const deleteMutation = useMutation({
        mutation: async (projectId: number) => {
            const agents = queryCache.getQueryData<ProjectAgent[]>(["agents", projectId]) ?? []
            disposeProjectSessions(projectId, agents.map(a => a.id))
            await useHttp()
                .delete(`/api/projects/${projectId}`, { onError: throwValidationError })
                .catch(failWith("Failed to delete project"))
            return projectId
        },
        onSuccess: projectId => {
            // Before the visit below, so the deleted project's unsaved files don't prompt to leave it.
            useEditorStore().closeProject(projectId)
            invalidate()
            const project = projects.value.find(p => p.id === projectId)
            if (project && page.props.project === project.slug) router.visit("/")
        },
    })

    function handleProjectDeleted(projectId: number) {
        return deleteMutation.mutateAsync(projectId)
    }

    const hideMutation = useMutation({
        mutation: async (project: Project) => {
            await useHttp({ hidden: true })
                .patch(`/api/projects/${project.id}/visibility`, { onError: throwValidationError })
                .catch(failWith("Failed to hide project"))
            return project
        },
        onSuccess: project => {
            invalidate()
            // Staying would re-open it on the next in-project navigation, putting it straight back.
            if (page.props.project === project.slug) router.visit("/")
        },
    })

    function handleProjectHidden(project: Project) {
        return hideMutation.mutateAsync(project)
    }

    return {
        projects,
        setActiveProject,
        refresh: invalidate,
        handleProjectHidden,
        deleting: deleteMutation.isLoading,
        handleProjectCreated,
        handleMoveProject,
        handleProjectUpdated,
        handleProjectDeleted,
    }
}
