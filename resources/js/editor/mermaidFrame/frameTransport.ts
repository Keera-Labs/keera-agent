import { createFrameClient, type FrameHandle } from './frameClient'
import { buildFrameDocument } from './frameDocument'

const RENDER_TIMEOUT_MS = 20_000
const WARM_IDLE_MS = 60_000
const FRAME_WIDTH = 1200
const FRAME_HEIGHT = 800

function randomToken(): string {
    const bytes = crypto.getRandomValues(new Uint8Array(16))
    return Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('')
}

let scriptPromise: Promise<string> | null = null

function loadFrameScript(): Promise<string> {
    scriptPromise ??= import('virtual:mermaid-frame-script').then(module => module.default)
    return scriptPromise
}

function openSandboxedFrame(script: Promise<string>): FrameHandle {
    const frame = document.createElement('iframe')
    frame.setAttribute('sandbox', 'allow-scripts')
    frame.setAttribute('aria-hidden', 'true')
    frame.tabIndex = -1
    frame.style.cssText = `position:fixed;left:-10000px;top:0;width:${FRAME_WIDTH}px;height:${FRAME_HEIGHT}px;border:0;visibility:hidden;pointer-events:none`
    document.body.appendChild(frame)
    script.then(code => {
        if (frame.isConnected) frame.srcdoc = buildFrameDocument(code, randomToken())
    })
    return {
        get contentWindow() { return frame.contentWindow },
        dispose: () => frame.remove(),
    }
}

export const frameTransport = createFrameClient({
    openFrame: () => openSandboxedFrame(loadFrameScript()),
    messages: window,
    createNonce: randomToken,
    timeoutMs: RENDER_TIMEOUT_MS,
    warmIdleMs: WARM_IDLE_MS,
})
