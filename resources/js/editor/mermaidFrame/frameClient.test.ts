import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createFrameClient, RENDER_TIMEOUT_MESSAGE, type FrameHandle } from './frameClient'

class FakeFrame implements FrameHandle {
    window = { postMessage: vi.fn() }
    dispose = vi.fn()
    get contentWindow() { return this.window as unknown as MessageEventSource }
}

function setup(timeoutMs = 1000) {
    const bus = new EventTarget()
    const frames: FakeFrame[] = []
    let nonceCounter = 0
    const render = createFrameClient({
        openFrame: () => {
            const frame = new FakeFrame()
            frames.push(frame)
            return frame
        },
        messages: {
            addEventListener: (_type, listener) => bus.addEventListener('message', listener as EventListener),
            removeEventListener: (_type, listener) => bus.removeEventListener('message', listener as EventListener),
        },
        createNonce: () => `nonce-${++nonceCounter}`,
        timeoutMs,
        warmIdleMs: 60_000,
    })
    const emit = (data: unknown, source: unknown) => {
        const event = new Event('message') as Event & { data: unknown; source: unknown }
        event.data = data
        event.source = source
        bus.dispatchEvent(event)
    }
    const request = { id: 'keera-mermaid-1', text: 'graph TD\nA --> B', theme: 'light' as const }
    return { render, frames, emit, request }
}

const flush = () => vi.advanceTimersByTimeAsync(0)

describe('frame client', () => {
    beforeEach(() => vi.useFakeTimers())
    afterEach(() => vi.useRealTimers())

    it('waits for ready, sends the request with a nonce and resolves with the frame result', async () => {
        const { render, frames, emit, request } = setup()
        const pending = render(request)
        await flush()
        expect(frames[0].window.postMessage).not.toHaveBeenCalled()

        emit({ type: 'ready' }, frames[0].window)
        await flush()
        expect(frames[0].window.postMessage).toHaveBeenCalledWith({ type: 'render', nonce: 'nonce-1', id: 'keera-mermaid-1', theme: 'light', text: 'graph TD\nA --> B' }, '*')

        emit({ type: 'result', nonce: 'nonce-1', ok: true, svg: '<svg/>' }, frames[0].window)
        await expect(pending).resolves.toEqual({ ok: true, svg: '<svg/>' })
        expect(frames[0].dispose).toHaveBeenCalled()
    })

    it('ignores results from any window other than the exact frame', async () => {
        const { render, frames, emit, request } = setup()
        const pending = render(request)
        emit({ type: 'ready' }, frames[0].window)
        await flush()
        emit({ type: 'result', nonce: 'nonce-1', ok: true, svg: '<svg id="forged"/>' }, { postMessage: vi.fn() })
        emit({ type: 'result', nonce: 'nonce-1', ok: true, svg: '<svg id="forged"/>' }, { top: true })
        emit({ type: 'result', nonce: 'nonce-1', ok: true, svg: '<svg id="real"/>' }, frames[0].window)
        await expect(pending).resolves.toEqual({ ok: true, svg: '<svg id="real"/>' })
    })

    it('ignores ready signals from other windows', async () => {
        const { render, frames, emit, request } = setup()
        render(request)
        emit({ type: 'ready' }, { postMessage: vi.fn() })
        await flush()
        expect(frames[0].window.postMessage).not.toHaveBeenCalled()
    })

    it('ignores results carrying the wrong nonce', async () => {
        const { render, frames, emit, request } = setup()
        const pending = render(request)
        emit({ type: 'ready' }, frames[0].window)
        await flush()
        emit({ type: 'result', nonce: 'stale', ok: true, svg: '<svg id="stale"/>' }, frames[0].window)
        emit({ type: 'result', nonce: 'nonce-1', ok: true, svg: '<svg id="fresh"/>' }, frames[0].window)
        await expect(pending).resolves.toEqual({ ok: true, svg: '<svg id="fresh"/>' })
    })

    it.each([
        ['malformed', { type: 'result', nonce: 'nonce-1' }],
        ['oversized', { type: 'result', nonce: 'nonce-1', ok: true, svg: 'a'.repeat(5_000_001) }],
        ['extra keys', { type: 'result', nonce: 'nonce-1', ok: true, svg: '<svg/>', extra: true }],
        ['string payload', 'result'],
    ])('ignores %s messages and times out when nothing valid arrives', async (_label, payload) => {
        const { render, frames, emit, request } = setup(500)
        const pending = render(request)
        emit({ type: 'ready' }, frames[0].window)
        await flush()
        emit(payload, frames[0].window)
        await vi.advanceTimersByTimeAsync(500)
        await expect(pending).resolves.toEqual({ ok: false, error: RENDER_TIMEOUT_MESSAGE })
    })

    it('times out when the frame never becomes ready and disposes it', async () => {
        const { render, frames, request } = setup(500)
        const pending = render(request)
        await vi.advanceTimersByTimeAsync(500)
        await expect(pending).resolves.toEqual({ ok: false, error: RENDER_TIMEOUT_MESSAGE })
        expect(frames[0].dispose).toHaveBeenCalled()
        expect(frames[0].window.postMessage).not.toHaveBeenCalled()
    })

    it('returns render errors from the frame', async () => {
        const { render, frames, emit, request } = setup()
        const pending = render(request)
        emit({ type: 'ready' }, frames[0].window)
        await flush()
        emit({ type: 'result', nonce: 'nonce-1', ok: false, error: 'Parse error on line 2' }, frames[0].window)
        await expect(pending).resolves.toEqual({ ok: false, error: 'Parse error on line 2' })
    })

    it('gives every render a fresh frame so one diagram cannot affect the next', async () => {
        const { render, frames, emit, request } = setup()
        const first = render(request)
        emit({ type: 'ready' }, frames[0].window)
        await flush()
        emit({ type: 'result', nonce: 'nonce-1', ok: true, svg: '<svg id="a"/>' }, frames[0].window)
        await first

        expect(frames).toHaveLength(2)
        const warm = frames[1]
        emit({ type: 'ready' }, warm.window)
        const second = render({ ...request, id: 'keera-mermaid-2' })
        await flush()
        expect(warm.window.postMessage).toHaveBeenCalledTimes(1)
        expect(frames[0].window.postMessage).toHaveBeenCalledTimes(1)
        emit({ type: 'result', nonce: 'nonce-2', ok: true, svg: '<svg id="b"/>' }, frames[0].window)
        emit({ type: 'result', nonce: 'nonce-2', ok: true, svg: '<svg id="b"/>' }, warm.window)
        await expect(second).resolves.toEqual({ ok: true, svg: '<svg id="b"/>' })
    })

    it('discards an idle warm frame', async () => {
        const { render, frames, emit, request } = setup()
        const pending = render(request)
        emit({ type: 'ready' }, frames[0].window)
        await flush()
        emit({ type: 'result', nonce: 'nonce-1', ok: true, svg: '<svg/>' }, frames[0].window)
        await pending
        await vi.advanceTimersByTimeAsync(60_000)
        expect(frames[1].dispose).toHaveBeenCalled()
    })
})
