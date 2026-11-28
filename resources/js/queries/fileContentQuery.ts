import { useHttp } from '@inertiajs/vue3'
import { defineQueryOptions } from '@pinia/colada'
import { failedBody, failedStatus, throwValidationError, ValidationError } from '@/utils/http'

export type FileContent = { path: string; content: string; etag: string; size: number; encoding: string }
export type SavedFile = { path: string; etag: string; size: number }

export class FileContentError extends Error {
    constructor(
        readonly status: number,
        message: string,
        // Set on 409: the etag of the file as it is now on disk.
        readonly etag?: string,
    ) {
        super(message)
    }
}

const contentUrl = (projectId: number, path: string) =>
    `/api/projects/${projectId}/files/content?path=${encodeURIComponent(path)}`

function contentError(error: unknown): unknown {
    const status = failedStatus(error)
    if (status === null) return error
    const body = failedBody(error)
    const message = error instanceof ValidationError
        ? error.message
        : typeof body?.error === 'string' ? body.error : ''
    return new FileContentError(status, message || `Request failed (${status})`, body?.etag as string | undefined)
}

export function fetchFileContent(projectId: number, path: string): Promise<FileContent> {
    return useHttp<Record<string, never>, FileContent>()
        .get(contentUrl(projectId, path))
        .catch(error => { throw contentError(error) })
}

export const saveRequestBody = (content: string, etag: string) => JSON.stringify({ content, etag })

async function saveFileContentOnUnload(projectId: number, path: string, content: string, etag: string): Promise<SavedFile> {
    const res = await fetch(contentUrl(projectId, path), {
        method: 'PUT',
        headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
        body: saveRequestBody(content, etag),
        keepalive: true,
    })
    const body = await res.json().catch(() => ({})) as { error?: unknown; etag?: string }
    if (res.ok) return body as SavedFile
    const message = typeof body.error === 'string' ? body.error : `Request failed (${res.status})`
    throw new FileContentError(res.status, message, body.etag)
}

export function saveFileContent(
    projectId: number,
    path: string,
    content: string,
    etag: string,
    { keepalive = false } = {},
): Promise<SavedFile> {
    if (keepalive) return saveFileContentOnUnload(projectId, path, content, etag)
    return useHttp<{ content: string; etag: string }, SavedFile>({ content, etag })
        .put(contentUrl(projectId, path), { onError: throwValidationError })
        .catch(error => { throw contentError(error) })
}

export const fileContentQuery = defineQueryOptions(({ projectId, path }: { projectId: number; path: string }) => ({
    key: ['projects', projectId, 'files', 'content', path],
    query: () => fetchFileContent(projectId, path),
    // The open buffer is the source of truth once loaded; every read must hit the disk.
    staleTime: 0,
    gcTime: 0,
}))
