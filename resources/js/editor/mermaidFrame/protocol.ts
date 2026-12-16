import type { MermaidTheme } from '../mermaidCore'

export const MAX_SOURCE_CHARS = 100_000
export const MAX_SVG_CHARS = 5_000_000
export const MAX_ERROR_CHARS = 2_000
export const MAX_NONCE_CHARS = 128

const DIAGRAM_ID_PATTERN = /^keera-mermaid-\d{1,9}$/

export interface RenderRequest {
    type: 'render'
    nonce: string
    id: string
    theme: MermaidTheme
    text: string
}

export type FrameMessage =
    | { type: 'ready' }
    | { type: 'result'; nonce: string; ok: true; svg: string }
    | { type: 'result'; nonce: string; ok: false; error: string }

function isPlainObject(value: unknown): value is Record<string, unknown> {
    return typeof value === 'object' && value !== null && Object.getPrototypeOf(value) === Object.prototype
}

function hasExactKeys(value: Record<string, unknown>, keys: string[]): boolean {
    const actual = Object.keys(value)
    return actual.length === keys.length && keys.every(key => actual.includes(key))
}

function isNonce(value: unknown): value is string {
    return typeof value === 'string' && value.length > 0 && value.length <= MAX_NONCE_CHARS
}

export function parseRenderRequest(data: unknown): RenderRequest | null {
    if (!isPlainObject(data) || !hasExactKeys(data, ['type', 'nonce', 'id', 'theme', 'text'])) return null
    const { type, nonce, id, theme, text } = data
    if (type !== 'render' || !isNonce(nonce)) return null
    if (typeof id !== 'string' || !DIAGRAM_ID_PATTERN.test(id)) return null
    if (theme !== 'light' && theme !== 'dark') return null
    if (typeof text !== 'string' || text.length > MAX_SOURCE_CHARS) return null
    return { type, nonce, id, theme, text }
}

export function parseFrameMessage(data: unknown): FrameMessage | null {
    if (!isPlainObject(data)) return null
    if (data.type === 'ready') return hasExactKeys(data, ['type']) ? { type: 'ready' } : null
    if (data.type !== 'result' || !isNonce(data.nonce)) return null
    if (data.ok === true && hasExactKeys(data, ['type', 'nonce', 'ok', 'svg'])) {
        if (typeof data.svg !== 'string' || data.svg.length > MAX_SVG_CHARS) return null
        return { type: 'result', nonce: data.nonce, ok: true, svg: data.svg }
    }
    if (data.ok === false && hasExactKeys(data, ['type', 'nonce', 'ok', 'error'])) {
        if (typeof data.error !== 'string' || data.error.length > MAX_ERROR_CHARS) return null
        return { type: 'result', nonce: data.nonce, ok: false, error: data.error }
    }
    return null
}
