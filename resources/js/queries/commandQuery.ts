import { useHttp } from '@inertiajs/vue3'
import { useQuery } from '@pinia/colada'
import { toValue, type MaybeRefOrGetter } from 'vue'
import type { Command, CommandRun } from '@/components/commands/types'
import { failedBody, failedStatus, throwValidationError, ValidationError } from '@/utils/http'

type CommandResourceObject = { type: 'commands'; id: string; attributes: Omit<Command, 'id'> }
type CommandRunResourceObject = { type: 'command_runs'; id: string; attributes: CommandRun }

export const COMMANDS_QUERY_KEY = ['commands']
export const COMMAND_RUNS_QUERY_KEY = ['command-runs']

export class CommandRequestError extends Error {
    constructor(readonly status: number, message: string) {
        super(message)
    }
}

export function parseCommand(resource: CommandResourceObject): Command {
    return { ...resource.attributes, id: Number(resource.id) }
}

const parseRun = (resource: CommandRunResourceObject): CommandRun => ({ id: resource.id, ...resource.attributes })

type Method = 'get' | 'post' | 'patch' | 'delete'

function requestError(error: unknown): unknown {
    const status = failedStatus(error)
    if (status === null) return error
    const body = failedBody(error)
    const message = error instanceof ValidationError
        ? error.message
        : [body?.detail, body?.error].find(m => typeof m === 'string') as string | undefined
    return new CommandRequestError(status, message || `Request failed (${status})`)
}

async function request<T>(url: string, init: { method?: Method; body?: object } = {}): Promise<T | null> {
    try {
        return await useHttp<object, T | null>(init.body ?? {})[init.method ?? 'get'](url, { onError: throwValidationError })
    } catch (error) {
        throw requestError(error)
    }
}

const worktreeQuery = (worktree: string | null) => (worktree ? `?${new URLSearchParams({ worktree })}` : '')

export async function fetchCommands(projectId: number): Promise<Command[]> {
    const document = await request<{ data: CommandResourceObject[] }>(`/api/projects/${projectId}/commands`)
    return document!.data.map(parseCommand)
}

export async function fetchCommandRuns(projectId: number): Promise<CommandRun[]> {
    const document = await request<{ data: CommandRunResourceObject[] }>(`/api/projects/${projectId}/command-runs`)
    return document!.data.map(parseRun)
}

export type CommandFields = Pick<Command, 'label' | 'command'>

export async function createCommand(projectId: number, fields: CommandFields): Promise<Command> {
    const document = await request<{ data: CommandResourceObject }>(`/api/projects/${projectId}/commands`, { method: 'post', body: fields })
    return parseCommand(document!.data)
}

export async function updateCommand(commandId: number, fields: Partial<CommandFields>): Promise<Command> {
    const document = await request<{ data: CommandResourceObject }>(`/api/commands/${commandId}`, { method: 'patch', body: fields })
    return parseCommand(document!.data)
}

export async function deleteCommand(commandId: number): Promise<void> {
    await request(`/api/commands/${commandId}`, { method: 'delete' })
}

export async function startCommandRun(commandId: number, worktree: string | null): Promise<CommandRun> {
    const document = await request<{ data: CommandRunResourceObject }>(`/api/commands/${commandId}/runs`, {
        method: 'post',
        body: worktree ? { worktree } : {},
    })
    return parseRun(document!.data)
}

export async function startAdhocRun(projectId: number, command: string, worktree: string | null): Promise<CommandRun> {
    const document = await request<{ data: CommandRunResourceObject }>(`/api/projects/${projectId}/command-runs`, {
        method: 'post',
        body: { command, worktree },
    })
    return parseRun(document!.data)
}

export async function stopRunById(projectId: number, runId: string): Promise<void> {
    await request(`/api/projects/${projectId}/command-runs/${encodeURIComponent(runId)}`, { method: 'delete' })
}

export async function stopCommandRun(commandId: number, worktree: string | null): Promise<void> {
    await request(`/api/commands/${commandId}/runs${worktreeQuery(worktree)}`, { method: 'delete' })
}

export function useCommands(projectIdSource: MaybeRefOrGetter<number | null>) {
    const projectId = () => toValue(projectIdSource)
    return useQuery({
        key: () => [...COMMANDS_QUERY_KEY, projectId()],
        query: () => fetchCommands(projectId()!),
        enabled: () => projectId() !== null,
        staleTime: 30_000,
    })
}

export function useCommandRuns(projectIdSource: MaybeRefOrGetter<number | null>) {
    const projectId = () => toValue(projectIdSource)
    return useQuery({
        key: () => [...COMMAND_RUNS_QUERY_KEY, projectId()],
        query: () => fetchCommandRuns(projectId()!),
        enabled: () => projectId() !== null,
        staleTime: 5_000,
        refetchOnWindowFocus: true,
    })
}
