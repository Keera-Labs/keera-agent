const DIRECTIVE_PATTERN = /%%\{[\s\S]*?\}%%/g
const UNTERMINATED_DIRECTIVE_PATTERN = /%%\{[\s\S]*$/
const FRONTMATTER_PATTERN = /^\s*---[^\S\r\n]*\r?\n[\s\S]*?\r?\n[^\S\r\n]*---[^\S\r\n]*(?:\r?\n|$)/
const REMOTE_CSS_URL_PATTERN = /url\s*\(\s*(?!['"]?\s*#)/i
const UNSAFE_MARKUP_PATTERN = /@import|image-set\s*\(|expression\s*\(|javascript:|<\s*(?:img|image|link|style|script|iframe|object|embed|video|audio|source|use|feimage|base|meta)\b|\bimg\s*:|\bicon\s*:|\bsrc\s*=|\bhref\s*=|\bxlink:href/i

export type PreparedMermaidSource =
    | { ok: true; text: string }
    | { ok: false; error: string }

function decodeEscapes(text: string): string {
    return text
        .replace(/\\u\{?([0-9a-f]{1,6})\}?/gi, (_m, hex: string) => String.fromCodePoint(parseInt(hex, 16)))
        .replace(/\\x([0-9a-f]{2})/gi, (_m, hex: string) => String.fromCharCode(parseInt(hex, 16)))
        .replace(/\\([0-9a-f]{1,6})\s?/gi, (_m, hex: string) => String.fromCodePoint(parseInt(hex, 16)))
        .replace(/&#x([0-9a-f]+);?/gi, (_m, hex: string) => String.fromCodePoint(parseInt(hex, 16)))
        .replace(/&#(\d+);?/g, (_m, dec: string) => String.fromCodePoint(Number(dec)))
        .replace(/(?<![&\w])#(\d+);/g, (_m, dec: string) => String.fromCodePoint(Number(dec)))
        .replace(/\/\*[\s\S]*?\*\//g, '')
}

function stripFrontmatterConfig(text: string): string {
    return text.replace(FRONTMATTER_PATTERN, frontmatter => {
        const kept: string[] = []
        let skippingConfig = false
        for (const line of frontmatter.split(/\r?\n/)) {
            if (/^config\s*:/i.test(line)) {
                skippingConfig = true
                continue
            }
            if (skippingConfig && /^\s/.test(line)) continue
            skippingConfig = false
            kept.push(line)
        }
        const hasBody = kept.some(line => line.trim() !== '' && line.trim() !== '---')
        return hasBody ? kept.join('\n') : ''
    })
}

export function prepareMermaidSource(source: string): PreparedMermaidSource {
    const text = stripFrontmatterConfig(source.replace(DIRECTIVE_PATTERN, '').replace(UNTERMINATED_DIRECTIVE_PATTERN, '')).trim()
    const decoded = decodeEscapes(text)
    if (REMOTE_CSS_URL_PATTERN.test(decoded) || UNSAFE_MARKUP_PATTERN.test(decoded)) {
        return { ok: false, error: 'Diagram references external resources or unsafe markup, which is not allowed' }
    }
    return { ok: true, text }
}
