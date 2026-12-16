import { formatMermaidError, renderWithMermaid, type MermaidApi } from './mermaidCore'
import type { MermaidTransport } from './mermaid'

let mermaidPromise: Promise<MermaidApi> | null = null

export function loadMermaid(): Promise<MermaidApi> {
    mermaidPromise ??= import('mermaid').then(module => module.default as unknown as MermaidApi)
    return mermaidPromise
}

export const inProcessTransport: MermaidTransport = async ({ id, text, theme }) => {
    try {
        const mermaid = await loadMermaid()
        return { ok: true, svg: await renderWithMermaid(mermaid, id, text, theme) }
    } catch (err) {
        return { ok: false, error: formatMermaidError(err) }
    }
}
