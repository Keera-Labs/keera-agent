import { formatMermaidError, renderWithMermaid, type MermaidApi } from '../mermaidCore'
import { MAX_ERROR_CHARS, parseRenderRequest, type FrameMessage } from './protocol'

interface FrameRuntimeHost {
    parent: { postMessage: (message: unknown, targetOrigin: string) => void }
    addEventListener: (type: 'message', listener: (event: MessageEvent) => void) => void
}

export function startMermaidFrame(host: FrameRuntimeHost, mermaid: MermaidApi): void {
    const post = (message: FrameMessage) => host.parent.postMessage(message, '*')

    host.addEventListener('message', async event => {
        if (event.source !== host.parent) return
        const request = parseRenderRequest(event.data)
        if (!request) return
        try {
            const svg = await renderWithMermaid(mermaid, request.id, request.text, request.theme)
            post({ type: 'result', nonce: request.nonce, ok: true, svg })
        } catch (err) {
            post({ type: 'result', nonce: request.nonce, ok: false, error: formatMermaidError(err).slice(0, MAX_ERROR_CHARS) })
        }
    })

    post({ type: 'ready' })
}
