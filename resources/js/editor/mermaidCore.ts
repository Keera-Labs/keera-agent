export type MermaidTheme = 'light' | 'dark'

export interface MermaidApi {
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

export function formatMermaidError(err: unknown): string {
    if (err instanceof Error) return err.message.trim() || 'Invalid Mermaid diagram syntax'
    if (typeof err === 'string' && err.trim()) return err.trim()
    return 'Invalid Mermaid diagram syntax'
}

export async function renderWithMermaid(mermaid: MermaidApi, id: string, text: string, theme: MermaidTheme): Promise<string> {
    mermaid.initialize({
        startOnLoad: false,
        securityLevel: 'strict',
        theme: theme === 'dark' ? 'dark' : 'default',
        suppressErrorRendering: true,
        secure: LOCKED_CONFIG_KEYS,
        dompurifyConfig: MERMAID_LABEL_SANITIZER_CONFIG,
    })
    try {
        const { svg } = await mermaid.render(id, text)
        return svg
    } finally {
        removeMermaidScratchElements(id)
    }
}

function removeMermaidScratchElements(id: string): void {
    if (typeof document === 'undefined') return
    document.getElementById(id)?.remove()
    document.getElementById(`d${id}`)?.remove()
}
