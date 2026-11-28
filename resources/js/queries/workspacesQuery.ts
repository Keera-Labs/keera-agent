import { useHttp, usePage } from "@inertiajs/vue3"
import { useMutation, useQuery, useQueryCache } from "@pinia/colada"
import { computed } from "vue"
import type { Workspace } from "@/types/type"
import { failWith, throwValidationError, ValidationError } from "@/utils/http"

export const WORKSPACES_QUERY_KEY = ["workspaces"]

type WorkspaceFields = { name?: string; description?: string; claude_config_dir?: string | null }

type WorkspaceResource = { id: string; attributes: Omit<Workspace, "id"> }
export type WorkspacesDocument = { data: WorkspaceResource[] }

export function fromWorkspacesDocument(doc: WorkspacesDocument): Workspace[] {
    return doc.data.map(({ id, attributes }) => ({ id: Number(id), ...attributes }))
}

function fetchWorkspaces(): Promise<Workspace[]> {
    return useHttp<Record<string, never>, WorkspacesDocument>()
        .get("/api/workspaces")
        .then(fromWorkspacesDocument, failWith("Failed to fetch workspaces"))
}

async function sendWorkspace(url: string, method: "post" | "patch" | "delete", fields: WorkspaceFields = {}) {
    try {
        await useHttp<WorkspaceFields>(fields)[method](url, { onError: throwValidationError })
    } catch (error) {
        if (error instanceof ValidationError && error.message) throw new Error(error.message)
        throw new Error(`Failed to ${method} workspace`, { cause: error })
    }
}

export default function useWorkspaces() {
    const page = usePage<{ workspaces?: WorkspacesDocument }>()
    const queryCache = useQueryCache()

    const query = useQuery({
        key: WORKSPACES_QUERY_KEY,
        query: fetchWorkspaces,
        initialData: () => (page.props.workspaces ? fromWorkspacesDocument(page.props.workspaces) : undefined),
        staleTime: 1000 * 30,
    })

    const invalidate = () => queryCache.invalidateQueries({ key: WORKSPACES_QUERY_KEY })

    const createMutation = useMutation({
        mutation: (data: { name: string; description?: string }) => sendWorkspace("/api/workspaces", "post", data),
        onSuccess: invalidate,
    })
    const updateMutation = useMutation({
        mutation: ({ id, ...data }: { id: number } & WorkspaceFields) =>
            sendWorkspace(`/api/workspaces/${id}`, "patch", data),
        onSuccess: invalidate,
    })
    const destroyMutation = useMutation({
        mutation: (id: number) => sendWorkspace(`/api/workspaces/${id}`, "delete"),
        onSuccess: invalidate,
    })

    const create = (data: { name: string; description?: string }, onSuccess?: () => void) =>
        createMutation.mutateAsync(data).then(onSuccess)

    const update = (data: { id: number } & WorkspaceFields, onSuccess?: () => void) =>
        updateMutation.mutateAsync(data).then(onSuccess)

    const destroy = (id: number, onSuccess?: () => void) =>
        destroyMutation.mutateAsync(id).then(onSuccess)

    return {
        workspaces: computed(() => query.data.value ?? []),
        creating: createMutation.isLoading,
        updating: updateMutation.isLoading,
        destroying: destroyMutation.isLoading,
        create,
        update,
        destroy,
    }
}
