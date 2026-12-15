import createDOMPurify, { type DOMPurify } from 'dompurify'
import { prepareMermaidSource } from './mermaidSource'

export type MermaidTheme = 'light' | 'dark'

export type MermaidRenderResult =
    | { ok: true; svg: string }
    | { ok: false; error: string; blocked?: true }

interface MermaidApi {
    initialize: (config: Record<string, unknown>) => void
    render: (id: string, text: string) => Promise<{ svg: string }>
}

const LOCKED_CONFIG_KEYS = [
    'secure',
    'securityLevel',
    'startOnLoad',
    'maxTextSize',
    'maxEdges',
    'suppressErrorRendering',
    'themeCSS',
    'themeVariables',
    'fontFamily',
    'altFontFamily',
    'htmlLabels',
    'dompurifyConfig',
    'flowchart',
    'sequence',
    'class',
    'gantt',
    'er',
    'state',
    'architecture',
    'layout',
    'look',
    'theme',
    'logLevel',
    'deterministicIds',
    'deterministicIDSeed',
    'arrowMarkerAbsolute',
]

const MERMAID_LABEL_SANITIZER_CONFIG = {
    FORBID_TAGS: ['img', 'image', 'style', 'link', 'script', 'iframe', 'object', 'embed', 'video', 'audio', 'source', 'use', 'feImage', 'base', 'meta'],
    FORBID_ATTR: ['src', 'srcset', 'href', 'xlink:href', 'style', 'background', 'poster'],
}

const MAX_CACHE_ENTRIES = 200
const renderCache = new Map<string, MermaidRenderResult>()

let mermaidPromise: Promise<MermaidApi> | null = null
let svgPurifier: DOMPurify | null = null
let renderSequence = 0
let renderQueue: Promise<unknown> = Promise.resolve()

export function loadMermaid(): Promise<MermaidApi> {
    mermaidPromise ??= import('mermaid').then(module => module.default as unknown as MermaidApi)
    return mermaidPromise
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

function formatError(err: unknown): string {
    if (err instanceof Error) return err.message.trim() || 'Invalid Mermaid diagram syntax'
    if (typeof err === 'string' && err.trim()) return err.trim()
    return 'Invalid Mermaid diagram syntax'
}

function cleanupStrayMermaidElements(id: string): void {
    if (typeof document === 'undefined') return
    document.getElementById(id)?.remove()
    document.getElementById(`d${id}`)?.remove()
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
            const mermaid = await loadMermaid()
            mermaid.initialize({
                startOnLoad: false,
                securityLevel: 'strict',
                theme: theme === 'dark' ? 'dark' : 'default',
                suppressErrorRendering: true,
                secure: LOCKED_CONFIG_KEYS,
                dompurifyConfig: MERMAID_LABEL_SANITIZER_CONFIG,
            })
            const { svg } = await mermaid.render(id, prepared.text)
            const sanitized = sanitizeMermaidSvg(svg)
            const result: MermaidRenderResult = sanitized
                ? { ok: true, svg: sanitized }
                : { ok: false, error: 'Diagram rendered empty output' }
            setCachedMermaid(trimmed, theme, result)
            return result
        } catch (err) {
            cleanupStrayMermaidElements(id)
            const result: MermaidRenderResult = { ok: false, error: formatError(err) }
            setCachedMermaid(trimmed, theme, result)
            return result
        }
    })

    renderQueue = task.catch(() => {})
    return task
}
