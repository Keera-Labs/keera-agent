import { http } from '@inertiajs/vue3'
import { vi, type Mock } from 'vitest'
import { withValidationErrorBodies } from '@/utils/http'

export type MockRequestInit = { method: string; headers: Record<string, unknown>; body?: unknown }

type MockReply = { ok?: boolean; status?: number; json?: () => unknown; text?: () => unknown } | null | undefined

type MockHandler = (...args: never[]) => unknown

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

const replyStatus = (reply: MockReply) => reply?.status ?? (reply?.ok === false ? 500 : 200)

export function mockHttp<T extends MockHandler>(handler: T): T extends Mock ? T : Mock<T> {
    const mock = (vi.isMockFunction(handler) ? handler : vi.fn(handler)) as unknown as Mock<(url: string, init: MockRequestInit) => unknown>
    vi.stubGlobal('fetch', mock)
    http.setClient(withValidationErrorBodies({
        async request(config) {
            const reply = (await mock(config.url, {
                method: config.method.toUpperCase(),
                headers: config.headers ?? {},
                body: config.data,
            })) as MockReply
            return { status: replyStatus(reply), data: reply ? await readBody(reply) : '', headers: {} }
        },
    }))
    return mock as never
}
