import { useHttp } from '@inertiajs/vue3'
import { useMutation, useQuery, useQueryCache } from '@pinia/colada'
import { computed, toValue, type MaybeRefOrGetter } from 'vue'
import type { Task } from '@/types/type'
import { failWith, throwValidationError } from '@/utils/http'

// JSON:API documents produced by TaskResource (app/resources/task_resource.py).
export type TaskResourceObject = { type: 'tasks'; id: string; attributes: Task }

export type TaskDocument = { data: TaskResourceObject }

// Pagination meta of a LengthAwarePaginator collection.
export type PaginationMeta = {
    total: number
    count: number
    per_page: number
    current_page: number
    last_page: number
    next_page: number | null
    previous_page: number | null
}

export type TaskCollectionDocument = { data: TaskResourceObject[]; meta?: PaginationMeta }

/** The first page of a project's tasks plus the project's total task count. */
export type TaskPage = { tasks: Task[]; total: number }

export function parseTask(resource: TaskResourceObject): Task {
    return { ...resource.attributes, id: Number(resource.id) }
}

export function parseTaskPage(document: TaskCollectionDocument): TaskPage {
    const tasks = document.data.map(parseTask)
    return { tasks, total: document.meta?.total ?? tasks.length }
}

export const TASKS_QUERY_KEY = 'tasks'

function fetchTasks(projectId: number): Promise<TaskPage> {
    return useHttp<Record<string, never>, TaskCollectionDocument>()
        .get(`/api/projects/${projectId}/tasks`)
        .then(parseTaskPage, failWith('Failed to fetch tasks'))
}

function sendTask(url: string, method: 'post' | 'patch', body: object): Promise<Task> {
    return useHttp<object, TaskDocument>(body)[method](url, { onError: throwValidationError })
        .then(document => parseTask(document.data), failWith(`Failed to ${method === 'post' ? 'create' : 'update'} task`))
}

export function useTasks(projectIdSource: MaybeRefOrGetter<number | null>) {
    const queryCache = useQueryCache()
    const projectId = () => toValue(projectIdSource)
    const key = () => [TASKS_QUERY_KEY, projectId()]

    const query = useQuery({
        key,
        query: () => fetchTasks(projectId()!),
        enabled: () => projectId() !== null,
        staleTime: 1000 * 30,
    })

    const invalidate = () => queryCache.invalidateQueries({ key: [TASKS_QUERY_KEY] })

    const create = useMutation({
        mutation: (data: { title: string; body: string; assignees: string[] }) =>
            sendTask(`/api/projects/${projectId()}/tasks`, 'post', data),
        onSuccess: invalidate,
    })

    const updateStatus = useMutation({
        mutation: ({ taskId, status }: { taskId: number; status: Task['status'] }) =>
            sendTask(`/api/tasks/${taskId}`, 'patch', { status }),
        onSuccess: invalidate,
    })

    const remove = useMutation({
        mutation: async (taskId: number) => {
            await useHttp()
                .delete(`/api/tasks/${taskId}`, { onError: throwValidationError })
                .catch(failWith('Failed to delete task'))
            return taskId
        },
        onSuccess: invalidate,
    })

    const tasks = computed<Task[]>(() => query.data.value?.tasks ?? [])
    const total = computed<number>(() => query.data.value?.total ?? 0)

    return {
        tasks,
        total,
        // The API serves a single page and ignores ?page=, so later pages cannot be fetched.
        hasMore: computed<boolean>(() => total.value > tasks.value.length),
        isLoading: query.isLoading,
        invalidate,
        create,
        updateStatus,
        remove,
    }
}
