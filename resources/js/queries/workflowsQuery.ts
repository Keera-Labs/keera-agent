import { useHttp } from '@inertiajs/vue3'
import { useQuery, useQueryCache } from '@pinia/colada'
import { computed, type MaybeRefOrGetter, toValue } from 'vue'
import { SETTINGS_SUMMARY_QUERY_KEY } from '@/queries/settingsSummaryQuery'

export const WORKFLOWS_URL = '/api/workflows'
export const WORKFLOWS_QUERY_KEY = ['workflows'] as const

export function projectWorkflowQueryKey(projectId: number) {
    return ['projects', projectId, 'workflow'] as const
}

export function projectTaskRulesQueryKey(projectId: number) {
    return ['projects', projectId, 'task-rules'] as const
}

export interface WorkflowStep {
    id: string
    name: string
    role: string
    pass_condition: string
    fail_action: string | null
}

export interface Workflow {
    id: number
    slug: string
    name: string
    description: string
    steps: WorkflowStep[]
    is_builtin: boolean
    is_default: boolean
}

export interface ResolvedProjectWorkflow {
    project_id: number
    mode: 'global' | 'custom'
    source: 'global' | 'custom'
    is_override: boolean
    workflow_id: number | null
    workflow_slug: string | null
    workflow_name: string | null
    steps: WorkflowStep[]
}

export interface ProjectTaskRules {
    task_rules: 'warn' | 'enforce'
    ownership_enforceable: boolean
}

export interface WorkflowPayload {
    name: string
    slug?: string
    description?: string
    steps: WorkflowStep[]
    is_default?: boolean
}

export interface WorkflowPatchPayload {
    name?: string
    slug?: string
    description?: string
    steps?: WorkflowStep[]
    is_default?: boolean
}

export interface ProjectWorkflowPayload {
    mode: 'global' | 'custom'
    workflow_id?: number | null
    custom_steps?: WorkflowStep[] | null
}

interface WorkflowResourceItem {
    id: number | string
    attributes: Omit<Workflow, 'id'> & { id?: number }
}

interface WorkflowsIndexResponse {
    data: WorkflowResourceItem[]
}

interface WorkflowSingleResponse {
    data: WorkflowResourceItem
}

interface ProjectWorkflowResponse {
    data: ResolvedProjectWorkflow
}

interface ProjectTaskRulesResponse {
    data: ProjectTaskRules
}

function normalizeWorkflowResource(item: WorkflowResourceItem): Workflow {
    const attrs = item.attributes
    return {
        id: Number(item.id ?? attrs.id),
        slug: attrs.slug,
        name: attrs.name,
        description: attrs.description ?? '',
        steps: Array.isArray(attrs.steps) ? attrs.steps : [],
        is_builtin: Boolean(attrs.is_builtin),
        is_default: Boolean(attrs.is_default),
    }
}

export function useWorkflows() {
    const request = useHttp<Record<string, never>, WorkflowsIndexResponse>()

    const query = useQuery({
        key: () => [...WORKFLOWS_QUERY_KEY],
        query: async () => {
            const response = await request.get(WORKFLOWS_URL)
            return (response?.data ?? []).map(normalizeWorkflowResource)
        },
        staleTime: 1000 * 30,
    })

    const workflows = computed<Workflow[]>(() => query.data.value ?? [])

    return {
        workflows,
        isLoading: query.isLoading,
        refetch: query.refetch,
    }
}

export function useProjectWorkflow(projectId: MaybeRefOrGetter<number | null>) {
    const request = useHttp<Record<string, never>, ProjectWorkflowResponse>()

    const query = useQuery({
        key: () => {
            const id = toValue(projectId)
            return id !== null ? [...projectWorkflowQueryKey(id)] : ['projects', 'none', 'workflow']
        },
        enabled: () => toValue(projectId) !== null,
        query: async () => {
            const id = toValue(projectId)
            if (id === null) return null
            const response = await request.get(`/api/projects/${id}/workflow`)
            return response?.data ?? null
        },
        staleTime: 1000 * 30,
    })

    return {
        projectWorkflow: computed<ResolvedProjectWorkflow | null>(() => query.data.value ?? null),
        isLoading: query.isLoading,
        refetch: query.refetch,
    }
}

export function useProjectTaskRules(projectId: MaybeRefOrGetter<number | null>) {
    const request = useHttp<Record<string, never>, ProjectTaskRulesResponse>()

    const query = useQuery({
        key: () => {
            const id = toValue(projectId)
            return id !== null
                ? [...projectTaskRulesQueryKey(id)]
                : ['projects', 'none', 'task-rules']
        },
        enabled: () => toValue(projectId) !== null,
        query: async () => {
            const id = toValue(projectId)
            if (id === null) return null
            const response = await request.get(`/api/projects/${id}/task-rules`)
            return response?.data ?? null
        },
        staleTime: 1000 * 30,
    })

    return {
        taskRules: computed<ProjectTaskRules | null>(() => query.data.value ?? null),
        isLoading: query.isLoading,
        refetch: query.refetch,
    }
}

function extractServerError(err: unknown): string | null {
    if (!err || typeof err !== 'object') return null
    const record = err as Record<string, unknown>
    if (typeof record.error === 'string' && record.error.trim()) return record.error
    const response = record.response as Record<string, unknown> | undefined
    const rawData = response?.data
    if (typeof rawData === 'string') {
        try {
            const parsed = JSON.parse(rawData) as Record<string, unknown>
            if (typeof parsed?.error === 'string' && parsed.error.trim()) return parsed.error
        } catch {
            return null
        }
    } else if (rawData && typeof rawData === 'object') {
        const dataRecord = rawData as Record<string, unknown>
        if (typeof dataRecord.error === 'string' && dataRecord.error.trim()) return dataRecord.error
    }
    return null
}

export function cloneWorkflowSteps(steps: WorkflowStep[]): WorkflowStep[] {
    return steps.map(step => ({
        id: step.id,
        name: step.name,
        role: step.role,
        pass_condition: step.pass_condition,
        fail_action: step.fail_action ?? null,
    }))
}

export function formatWorkflowSummary(steps: WorkflowStep[]): string {
    return steps.map(step => step.name).join(' → ')
}

export function insertWorkflowStep(
    steps: WorkflowStep[],
    step: WorkflowStep,
): { steps: WorkflowStep[]; insertedAt: number } {
    const next = [...steps]
    const insertedAt = next.length > 0 && next[next.length - 1].role === 'You' ? next.length - 1 : next.length
    next.splice(insertedAt, 0, step)
    return { steps: next, insertedAt }
}

async function runWorkflowMutation<T>(
    execute: (options: { onError: (errors: Record<string, string>) => void }) => Promise<T>,
    fallbackMessage: string,
): Promise<T> {
    try {
        return await execute({
            onError: errors => {
                const message = extractServerError(errors) ?? fallbackMessage
                throw new Error(message, { cause: errors })
            },
        })
    } catch (err) {
        const message = extractServerError(err)
        if (message) throw new Error(message, { cause: err })
        throw err
    }
}

export function useWorkflowMutations() {
    const queryCache = useQueryCache()

    async function invalidateGlobal() {
        await Promise.all([
            queryCache.invalidateQueries({ key: [...WORKFLOWS_QUERY_KEY] }),
            queryCache.invalidateQueries({ key: SETTINGS_SUMMARY_QUERY_KEY }),
        ])
    }

    async function invalidateProject(projectId: number) {
        await Promise.all([
            queryCache.invalidateQueries({ key: [...projectWorkflowQueryKey(projectId)] }),
            queryCache.invalidateQueries({ key: SETTINGS_SUMMARY_QUERY_KEY }),
        ])
    }

    async function createWorkflow(payload: WorkflowPayload): Promise<Workflow> {
        const request = useHttp<WorkflowPayload, WorkflowSingleResponse>(payload)
        const response = await runWorkflowMutation(
            options => request.post(WORKFLOWS_URL, options),
            'Failed to create workflow.',
        )
        await invalidateGlobal()
        return normalizeWorkflowResource(response.data)
    }

    async function updateWorkflow(workflowId: number, payload: WorkflowPatchPayload): Promise<Workflow> {
        const request = useHttp<WorkflowPatchPayload, WorkflowSingleResponse>(payload)
        const response = await runWorkflowMutation(
            options => request.patch(`${WORKFLOWS_URL}/${workflowId}`, options),
            'Failed to update workflow.',
        )
        await invalidateGlobal()
        return normalizeWorkflowResource(response.data)
    }

    async function deleteWorkflow(workflowId: number): Promise<void> {
        const request = useHttp<Record<string, never>, unknown>()
        await runWorkflowMutation(
            options => request.delete(`${WORKFLOWS_URL}/${workflowId}`, options),
            'Failed to delete workflow.',
        )
        await invalidateGlobal()
    }

    async function updateProjectWorkflow(
        projectId: number,
        payload: ProjectWorkflowPayload,
    ): Promise<ResolvedProjectWorkflow> {
        const request = useHttp<ProjectWorkflowPayload, ProjectWorkflowResponse>(payload)
        const response = await runWorkflowMutation(
            options => request.put(`/api/projects/${projectId}/workflow`, options),
            'Failed to update project workflow.',
        )
        await invalidateProject(projectId)
        return response.data
    }

    async function resetProjectWorkflow(projectId: number): Promise<void> {
        const request = useHttp<Record<string, never>, unknown>()
        await runWorkflowMutation(
            options => request.delete(`/api/projects/${projectId}/workflow`, options),
            'Failed to reset project workflow.',
        )
        await invalidateProject(projectId)
    }

    async function updateProjectTaskRules(
        projectId: number,
        taskRules: 'warn' | 'enforce',
    ): Promise<ProjectTaskRules> {
        const request = useHttp<{ task_rules: 'warn' | 'enforce' }, ProjectTaskRulesResponse>({
            task_rules: taskRules,
        })
        const response = await runWorkflowMutation(
            options => request.put(`/api/projects/${projectId}/task-rules`, options),
            'Failed to update task rules.',
        )
        await Promise.all([
            queryCache.invalidateQueries({ key: [...projectTaskRulesQueryKey(projectId)] }),
            queryCache.invalidateQueries({ key: SETTINGS_SUMMARY_QUERY_KEY }),
        ])
        return response.data
    }

    return {
        createWorkflow,
        updateWorkflow,
        deleteWorkflow,
        updateProjectWorkflow,
        resetProjectWorkflow,
        updateProjectTaskRules,
    }
}
