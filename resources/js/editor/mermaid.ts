import createDOMPurify, { type DOMPurify } from 'dompurify'
import { formatMermaidError, type MermaidTheme } from './mermaidCore'
import { prepareMermaidSource } from './mermaidSource'

export type { MermaidTheme }

export type MermaidRenderResult =
    | { ok: true; svg: string }
    | { ok: false; error: string; blocked?: true }

export interface MermaidTransportRequest {
    id: string
    text: string
    theme: MermaidTheme
}

export type MermaidTransportResult = { ok: true; svg: string } | { ok: false; error: string }

export type MermaidTransport = (request: MermaidTransportRequest) => Promise<MermaidTransportResult>

const MAX_CACHE_ENTRIES = 200
const renderCache = new Map<string, MermaidRenderResult>()

let transport: MermaidTransport | null = null
let svgPurifier: DOMPurify | null = null
let renderSequence = 0
let renderQueue: Promise<unknown> = Promise.resolve()

export function setMermaidTransport(next: MermaidTransport | null): void {
    transport = next
}

async function resolveTransport(): Promise<MermaidTransport> {
    transport ??= (await import('./mermaidFrame/frameTransport')).frameTransport
    return transport
}

function cacheKey(source: string, theme: MermaidTheme): string {
    return `${theme}\0${source}`
}

export function getCachedMermaid(source: string, theme: MermaidTheme): MermaidRenderResult | undefined {
    return renderCache.get(cacheKey(source, theme))
}

export function clearMermaidCache(): void {
    renderCache.clear()
}

function setCachedMermaid(source: string, theme: MermaidTheme, result: MermaidRenderResult): void {
    const key = cacheKey(source, theme)
    if (renderCache.size >= MAX_CACHE_ENTRIES && !renderCache.has(key)) {
        const oldestKey = renderCache.keys().next().value
        if (oldestKey !== undefined) renderCache.delete(oldestKey)
    }
    renderCache.set(key, result)
}

const FORBIDDEN_CSS_PATTERN = /@import|expression\s*\(|javascript:|image-set\s*\(|\bsrc\s*\(|behavior\s*:|-moz-binding|\\/i
const CSS_URL_PATTERN = /url\(\s*(['"]?)\s*([^'")]*)/gi
const REFERENCE_ATTRIBUTES = new Set(['href', 'xlink:href', 'src', 'srcset', 'action', 'formaction', 'poster', 'background'])
const SAME_DOCUMENT_REFERENCE = /^#[^\s]+$/

function isSafeCss(css: string): boolean {
    if (FORBIDDEN_CSS_PATTERN.test(css)) return false
    for (const match of css.matchAll(CSS_URL_PATTERN)) {
        if (!match[2].startsWith('#')) return false
    }
    return true
}

function svgSanitizer(): DOMPurify {
    if (svgPurifier) return svgPurifier
    const purifier = createDOMPurify(window)
    purifier.addHook('uponSanitizeElement', (node, data) => {
        if (data.tagName === 'style' && !isSafeCss(node.textContent ?? '')) node.parentNode?.removeChild(node)
    })
    purifier.addHook('uponSanitizeAttribute', (_node, data) => {
        const value = data.attrValue.trim()
        const safe = REFERENCE_ATTRIBUTES.has(data.attrName) ? SAME_DOCUMENT_REFERENCE.test(value) : isSafeCss(value)
        if (!safe) data.keepAttr = false
    })
    svgPurifier = purifier
    return purifier
}

export function sanitizeMermaidSvg(rawSvg: string): string {
    if (typeof window === 'undefined') return ''
    return svgSanitizer().sanitize(rawSvg, {
        USE_PROFILES: { svg: true, svgFilters: true, html: true },
        ADD_TAGS: ['foreignObject'],
        HTML_INTEGRATION_POINTS: { foreignobject: true },
        FORBID_TAGS: ['script', 'iframe', 'object', 'embed', 'form', 'input', 'textarea', 'select', 'button', 'audio', 'video', 'img', 'animate', 'set', 'link', 'meta', 'base'],
    })
}

export function mountSanitizedSvg(container: HTMLElement, svg: string): void {
    if (typeof window === 'undefined' || typeof DOMParser === 'undefined') return
    const parsed = new DOMParser().parseFromString(svg, 'text/html')
    const svgElement = parsed.body.querySelector('svg')
    if (!svgElement) {
        container.replaceChildren()
        return
    }
    applyNaturalSize(svgElement)
    container.replaceChildren(document.importNode(svgElement, true))
}

function applyNaturalSize(svgElement: SVGElement): void {
    const viewBoxWidth = Number(svgElement.getAttribute('viewBox')?.trim().split(/[\s,]+/)[2])
    if (!Number.isFinite(viewBoxWidth) || viewBoxWidth <= 0) return
    svgElement.setAttribute('width', String(Math.ceil(viewBoxWidth)))
    svgElement.style.maxWidth = 'none'
}

export function renderMermaidDiagram(source: string, theme: MermaidTheme): Promise<MermaidRenderResult> {
    if (typeof window === 'undefined' || typeof document === 'undefined') {
        return Promise.resolve({ ok: false, error: 'Mermaid rendering requires a browser environment' })
    }

    const trimmed = source.trim()
    const cached = getCachedMermaid(trimmed, theme)
    if (cached) return Promise.resolve(cached)

    const task = renderQueue.then(async (): Promise<MermaidRenderResult> => {
        const again = getCachedMermaid(trimmed, theme)
        if (again) return again

        const prepared = prepareMermaidSource(trimmed)
        if (!prepared.ok) {
            const rejected: MermaidRenderResult = { ok: false, error: prepared.error, blocked: true }
            setCachedMermaid(trimmed, theme, rejected)
            return rejected
        }

        const id = `keera-mermaid-${++renderSequence}`
        try {
            const render = await resolveTransport()
            const outcome = await render({ id, text: prepared.text, theme })
            if (!outcome.ok) {
                const failed: MermaidRenderResult = { ok: false, error: outcome.error }
                setCachedMermaid(trimmed, theme, failed)
                return failed
            }
            const sanitized = sanitizeMermaidSvg(outcome.svg)
            const result: MermaidRenderResult = sanitized
                ? { ok: true, svg: sanitized }
                : { ok: false, error: 'Diagram rendered empty output' }
            setCachedMermaid(trimmed, theme, result)
            return result
        } catch (err) {
            const result: MermaidRenderResult = { ok: false, error: formatMermaidError(err) }
            setCachedMermaid(trimmed, theme, result)
            return result
        }
    })

    renderQueue = task.catch(() => {})
    return task
}
