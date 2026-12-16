import { beforeEach, describe, expect, it, vi } from 'vitest'
import { startMermaidFrame } from './frameRuntime'

const request = { type: 'render', nonce: 'n1', id: 'keera-mermaid-1', theme: 'dark', text: 'graph TD\nA --> B' }

function setup() {
    const parent = { postMessage: vi.fn() }
    let listener: (event: MessageEvent) => Promise<void> = async () => {}
    const host = {
        parent,
        addEventListener: (_type: 'message', next: (event: MessageEvent) => void) => { listener = next as never },
    }
    const mermaid = { initialize: vi.fn(), render: vi.fn() }
    startMermaidFrame(host, mermaid)
    const send = (data: unknown, source: unknown = parent) => listener({ data, source } as MessageEvent)
    return { parent, mermaid, send }
}

describe('startMermaidFrame', () => {
    let env: ReturnType<typeof setup>

    beforeEach(() => {
        env = setup()
    })

    it('announces readiness to the parent', () => {
        expect(env.parent.postMessage).toHaveBeenCalledWith({ type: 'ready' }, '*')
    })

    it('renders requests from the parent and echoes the nonce', async () => {
        env.mermaid.render.mockResolvedValue({ svg: '<svg id="keera-mermaid-1"/>' })
        await env.send(request)
        expect(env.mermaid.initialize).toHaveBeenCalledWith(expect.objectContaining({ securityLevel: 'strict', theme: 'dark' }))
        expect(env.mermaid.render).toHaveBeenCalledWith('keera-mermaid-1', 'graph TD\nA --> B')
        expect(env.parent.postMessage).toHaveBeenLastCalledWith({ type: 'result', nonce: 'n1', ok: true, svg: '<svg id="keera-mermaid-1"/>' }, '*')
    })

    it('reports parse errors with the same nonce', async () => {
        env.mermaid.render.mockRejectedValue(new Error('Parse error on line 2'))
        await env.send(request)
        expect(env.parent.postMessage).toHaveBeenLastCalledWith({ type: 'result', nonce: 'n1', ok: false, error: 'Parse error on line 2' }, '*')
    })

    it('ignores messages from anything but the parent', async () => {
        await env.send(request, { postMessage: vi.fn() })
        expect(env.mermaid.render).not.toHaveBeenCalled()
    })

    it('ignores malformed requests', async () => {
        await env.send({ ...request, id: '"><script>' })
        await env.send('render')
        expect(env.mermaid.render).not.toHaveBeenCalled()
        expect(env.parent.postMessage).toHaveBeenCalledTimes(1)
    })
})
