import type { MermaidTheme } from '../mermaidCore'
import { parseFrameMessage } from './protocol'

export interface FrameRenderRequest {
    id: string
    text: string
    theme: MermaidTheme
}

export type FrameRenderResult = { ok: true; svg: string } | { ok: false; error: string }

export interface FrameHandle {
    readonly contentWindow: MessageEventSource | null
    dispose: () => void
}

interface MessageSource {
    addEventListener: (type: 'message', listener: (event: MessageEvent) => void) => void
    removeEventListener: (type: 'message', listener: (event: MessageEvent) => void) => void
}

export interface FrameClientOptions {
    openFrame: () => FrameHandle
    messages: MessageSource
    createNonce: () => string
    timeoutMs: number
    warmIdleMs: number
}

interface OpenFrame {
    handle: FrameHandle
    ready: Promise<void>
    dispose: () => void
}

export const RENDER_TIMEOUT_MESSAGE = 'Mermaid rendering timed out'

export function createFrameClient(options: FrameClientOptions): (request: FrameRenderRequest) => Promise<FrameRenderResult> {
    let warmFrame: OpenFrame | null = null
    let warmIdleTimer: ReturnType<typeof setTimeout> | null = null

    function openFrame(): OpenFrame {
        const handle = options.openFrame()
        let onMessage: (event: MessageEvent) => void = () => {}
        const ready = new Promise<void>(resolve => {
            onMessage = event => {
                if (event.source !== handle.contentWindow) return
                if (parseFrameMessage(event.data)?.type !== 'ready') return
                options.messages.removeEventListener('message', onMessage)
                resolve()
            }
            options.messages.addEventListener('message', onMessage)
        })
        return {
            handle,
            ready,
            dispose: () => {
                options.messages.removeEventListener('message', onMessage)
                handle.dispose()
            },
        }
    }

    function discardWarmFrame() {
        if (warmIdleTimer) clearTimeout(warmIdleTimer)
        warmIdleTimer = null
        warmFrame?.dispose()
        warmFrame = null
    }

    function warmNextFrame() {
        discardWarmFrame()
        warmFrame = openFrame()
        warmIdleTimer = setTimeout(discardWarmFrame, options.warmIdleMs)
    }

    function takeFrame(): OpenFrame {
        const frame = warmFrame ?? openFrame()
        warmFrame = null
        if (warmIdleTimer) clearTimeout(warmIdleTimer)
        warmIdleTimer = null
        return frame
    }

    function awaitResult(frame: OpenFrame, nonce: string): { result: Promise<FrameRenderResult>; stop: () => void } {
        let stop = () => {}
        const result = new Promise<FrameRenderResult>(resolve => {
            const onMessage = (event: MessageEvent) => {
                if (event.source !== frame.handle.contentWindow) return
                const message = parseFrameMessage(event.data)
                if (message?.type !== 'result' || message.nonce !== nonce) return
                resolve(message.ok ? { ok: true, svg: message.svg } : { ok: false, error: message.error })
            }
            options.messages.addEventListener('message', onMessage)
            stop = () => options.messages.removeEventListener('message', onMessage)
        })
        return { result, stop }
    }

    return async request => {
        const frame = takeFrame()
        const nonce = options.createNonce()
        let timer: ReturnType<typeof setTimeout> | null = null
        const timeout = new Promise<FrameRenderResult>(resolve => {
            timer = setTimeout(() => resolve({ ok: false, error: RENDER_TIMEOUT_MESSAGE }), options.timeoutMs)
        })
        const pending = awaitResult(frame, nonce)
        try {
            const outcome = await Promise.race([
                frame.ready.then(() => {
                    const target = frame.handle.contentWindow as Window | null
                    target?.postMessage({ type: 'render', nonce, id: request.id, theme: request.theme, text: request.text }, '*')
                    return pending.result
                }),
                timeout,
            ])
            return outcome
        } finally {
            if (timer) clearTimeout(timer)
            pending.stop()
            frame.dispose()
            warmNextFrame()
        }
    }
}
