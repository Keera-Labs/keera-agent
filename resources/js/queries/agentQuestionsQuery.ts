import { useHttp } from '@inertiajs/vue3'
import { useMutation, useQuery, useQueryCache } from '@pinia/colada'
import { computed, toValue, type MaybeRefOrGetter } from 'vue'
import { useRefetchInterval } from '@/composables/useRefetchInterval'
import { AGENT_SUMMARIES_QUERY_KEY } from '@/queries/agentSummariesQuery'
import { failedBody, failedStatus, failWith, throwValidationError, ValidationError } from '@/utils/http'

export const AGENT_QUESTIONS_QUERY_KEY = ['agent-questions']
const INBOX_QUERY_KEY = [...AGENT_QUESTIONS_QUERY_KEY, 'inbox']

export interface AgentQuestionOption {
    label: string
    description: string | null
    recommended: boolean
}

export type AgentQuestionStatus = 'pending' | 'answered'
export type AgentQuestionKind = 'question' | 'permission'

export interface AgentQuestion {
    id: number
    agent_id: number
    project_id: number | null
    tool_use_id: string | null
    kind: AgentQuestionKind
    question: string
    header: string | null
    detail: string | null
    options: AgentQuestionOption[]
    multi_select: boolean
    status: AgentQuestionStatus
    answer: string | null
    answered_at: string | null
    created_at: string | null
    agent_name?: string
    agent_type?: string
    agent_model?: string | null
    task_id?: number | null
    worktree?: string | null
    project_name?: string | null
    project_slug?: string | null
}

export interface AgentQuestionAnswer {
    choices: string[]
    text: string
}

interface AgentQuestionResource {
    id: string
    attributes: Omit<AgentQuestion, 'id'>
}

const NAIVE_TIMESTAMP = /^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(\.\d+)?$/

export function utcTimestamp(value: string | null): string | null {
    if (!value || !NAIVE_TIMESTAMP.test(value)) return value
    return `${value.replace(' ', 'T')}Z`
}

function fromResource({ id, attributes }: AgentQuestionResource): AgentQuestion {
    return {
        ...attributes,
        kind: attributes.kind ?? 'question',
        id: Number(id),
        created_at: utcTimestamp(attributes.created_at),
        answered_at: utcTimestamp(attributes.answered_at),
    }
}

function fetchQuestions(url: string): Promise<AgentQuestion[]> {
    return useHttp<Record<string, never>, { data?: AgentQuestionResource[] }>()
        .get(url)
        .then(json => (json.data ?? []).map(fromResource), failWith('Failed to fetch agent questions'))
}

export function useAgentQuestions(agentIdSource: MaybeRefOrGetter<number | null>) {
    const agentId = () => toValue(agentIdSource)
    const query = useQuery({
        key: () => [...AGENT_QUESTIONS_QUERY_KEY, agentId()],
        query: () => fetchQuestions(`/api/agents/${agentId()}/questions`),
        enabled: () => agentId() !== null,
    })
    const questions = computed(() => query.data.value ?? [])
    const pending = computed(() => questions.value.find(question => question.status === 'pending') ?? null)
    return { questions, pending, isLoading: query.isLoading }
}

export function useInboxQuestions(status: AgentQuestionStatus) {
    const query = useQuery({
        key: [...INBOX_QUERY_KEY, status],
        query: () => fetchQuestions(`/api/agent-questions?status=${status}`),
        staleTime: 1000 * 5,
    })
    useRefetchInterval(query.refetch, 1000 * 10)
    const questions = computed(() => query.data.value ?? [])
    return { questions, isLoading: query.isLoading }
}

export class AnswerError extends Error {
    constructor(message: string, readonly status: number) {
        super(message)
    }
}

function answerError(error: unknown): unknown {
    const status = failedStatus(error)
    if (status === null) return error
    const body = failedBody(error)
    const message = error instanceof ValidationError ? error.message : typeof body?.error === 'string' ? body.error : ''
    return new AnswerError(message || 'Failed to send the answer', status)
}

function postAnswer(questionId: number, answer: AgentQuestionAnswer): Promise<AgentQuestion> {
    return useHttp<AgentQuestionAnswer, { data: AgentQuestionResource }>(answer)
        .post(`/api/agent-questions/${questionId}/answer`, { onError: throwValidationError })
        .then(json => fromResource(json.data), error => { throw answerError(error) })
}

export function useAnswerQuestion() {
    const queryCache = useQueryCache()
    return useMutation({
        mutation: ({ questionId, answer }: { questionId: number; answer: AgentQuestionAnswer }) =>
            postAnswer(questionId, answer),
        onSettled: () => {
            queryCache.invalidateQueries({ key: AGENT_QUESTIONS_QUERY_KEY })
            queryCache.invalidateQueries({ key: AGENT_SUMMARIES_QUERY_KEY })
            queryCache.invalidateQueries({ key: ['agents'] })
        },
    })
}
