import { http } from '@inertiajs/vue3'

type HttpClient = ReturnType<typeof http.getClient>
type HttpResponse = Awaited<ReturnType<HttpClient['request']>>
type ResponseBody = Record<string, unknown>
export type ValidationErrors = Record<string, string | string[]>

const firstMessage = (value: string | string[] | undefined) => (Array.isArray(value) ? value[0] : value)

export class ValidationError extends Error {
    constructor(readonly errors: ValidationErrors) {
        const message = firstMessage(Object.values(errors)[0])
        super(message?.replace(/^Value error, /, '') ?? '')
    }
}

export function throwValidationError(errors: ValidationErrors): never {
    throw new ValidationError(errors)
}

export function failWith(message: string) {
    return (error: unknown): never => {
        throw new Error(message, { cause: error })
    }
}

function parseBody(data: string | undefined): ResponseBody | null {
    try {
        const body: unknown = JSON.parse(data ?? '')
        return body !== null && typeof body === 'object' ? (body as ResponseBody) : null
    } catch {
        return null
    }
}

export function failedResponse(error: unknown): HttpResponse | null {
    if (!(error instanceof Error) || error.name !== 'HttpResponseError' || !('response' in error)) return null
    return error.response as HttpResponse
}

export function failedBody(error: unknown): ResponseBody | null {
    return parseBody(failedResponse(error)?.data)
}

export function failedFields(error: unknown): Record<string, unknown> | null {
    return error instanceof ValidationError ? error.errors : failedBody(error)
}

export function ignoreFailedResponse(error: unknown): null {
    if (failedStatus(error) === null) throw error
    return null
}

export function failedStatus(error: unknown): number | null {
    if (error instanceof ValidationError) return 422
    return failedResponse(error)?.status ?? null
}

export function errorMessage(error: unknown, fallback: string, networkMessage = fallback): string {
    if (error instanceof ValidationError) return error.message || fallback
    if (!failedResponse(error)) return networkMessage
    const body = failedBody(error)
    const message = [body?.error, body?.detail].find(value => typeof value === 'string')
    return (message as string | undefined) ?? fallback
}

function withErrorsKey(response: HttpResponse): HttpResponse {
    if (response.status !== 422 || response.headers['x-inertia']) return response
    const body = parseBody(response.data)
    if (!body || 'errors' in body) return response
    const errors = Object.fromEntries(Object.entries(body).filter(([, value]) => typeof value === 'string'))
    return { ...response, data: JSON.stringify({ errors }) }
}

export function withValidationErrorBodies(client: HttpClient): HttpClient {
    return {
        async request(config) {
            try {
                return withErrorsKey(await client.request(config))
            } catch (error) {
                const response = failedResponse(error)
                if (response) Object.assign(response, withErrorsKey(response))
                throw error
            }
        },
    }
}
