import { http } from '@inertiajs/vue3'
import { vi, type Mock, type MockInstance } from 'vitest'
import { withValidationErrorBodies } from '@/utils/http'

export type MockRequestInit = { method: string; headers: Record<string, unknown>; body?: unknown }

type MockReply = { ok?: boolean; status?: number; json?: () => unknown; text?: () => unknown } | null | undefined

type MockHandler = (...args: never[]) => unknown

type AnyMock = MockInstance<any>

function asJson(text: string): string {
    if (!text) return ''
    try {
        JSON.parse(text)
        return text
    } catch {
        return JSON.stringify(text)
    }
}

async function readBody(reply: NonNullable<MockReply>): Promise<string> {
    if (typeof reply.text === 'function') return asJson(String(await reply.text()))
    if (typeof reply.json !== 'function') return ''
    try {
        const body = await reply.json()
        return body === undefined ? '' : JSON.stringify(body)
    } catch {
        return ''
    }
}

function failedRequest(url: string, response: { status: number; data: string; headers: Record<string, string> }): Error {
    return Object.assign(new Error(`Request failed with status ${response.status}`), { name: 'HttpResponseError', response, url })
}

type HttpMock = Mock<(url: string, init: MockRequestInit) => unknown>

let current: HttpMock = vi.fn()

export const mockedHttp = (): HttpMock => current

const replyStatus = (reply: MockReply) => reply?.status ?? (reply?.ok === false ? 500 : 200)

export function mockHttp<T extends MockHandler | AnyMock>(handler: T): T extends AnyMock ? T : Mock<Extract<T, MockHandler>> {
    const mock = (vi.isMockFunction(handler) ? handler : vi.fn(handler)) as unknown as HttpMock
    current = mock
    http.setClient(withValidationErrorBodies({
        async request(config) {
            const reply = (await mock(config.url, {
                method: config.method.toUpperCase(),
                headers: config.headers ?? {},
                body: config.data,
            })) as MockReply
            const status = replyStatus(reply)
            if (status >= 400 && status !== 422) throw failedRequest(config.url, { status, data: reply?.text ? String(await reply.text()) : await readBody(reply ?? {}), headers: {} })
            return { status, data: reply ? await readBody(reply) : '', headers: {} }
        },
    }))
    return mock as never
}
