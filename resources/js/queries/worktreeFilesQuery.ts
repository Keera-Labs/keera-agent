import { useHttp } from '@inertiajs/vue3'
import { useMutation, useQuery, useQueryCache } from '@pinia/colada'
import { toValue, type MaybeRefOrGetter } from 'vue'
import { failWith, throwValidationError, ValidationError } from '@/utils/http'

type WorktreeFilesDocument = { data: { paths: string[] } }

export const worktreeFilesKey = (projectId: number) => ['worktree-files', projectId]

const url = (projectId: number) => `/api/projects/${projectId}/worktree-files`

export function fetchWorktreeFiles(projectId: number): Promise<string[]> {
    return useHttp<Record<string, never>, WorktreeFilesDocument>()
        .get(url(projectId))
        .then(document => document.data.paths, failWith('Failed to load worktree files'))
}

export function saveWorktreeFiles(projectId: number, paths: string[]): Promise<string[]> {
    return useHttp<{ paths: string[] }, WorktreeFilesDocument>({ paths })
        .put(url(projectId), { onError: throwValidationError })
        .then(document => document.data.paths, error => {
            throw new Error((error instanceof ValidationError && error.message) || 'Failed to save worktree files')
        })
}

export function useWorktreeFiles(projectId: MaybeRefOrGetter<number>) {
    const queryCache = useQueryCache()

    const query = useQuery({
        key: () => worktreeFilesKey(toValue(projectId)),
        query: () => fetchWorktreeFiles(toValue(projectId)),
    })

    const save = useMutation({
        mutation: (paths: string[]) => saveWorktreeFiles(toValue(projectId), paths),
        onSuccess: paths => queryCache.setQueryData(worktreeFilesKey(toValue(projectId)), paths),
    })

    return { paths: query.data, isLoading: query.isLoading, refetch: query.refetch, save: save.mutateAsync }
}
