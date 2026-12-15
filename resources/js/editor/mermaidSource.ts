const DIRECTIVE_PATTERN = /%%\{[\s\S]*?\}%%/g
const UNTERMINATED_DIRECTIVE_PATTERN = /%%\{[\s\S]*$/
const FRONTMATTER_PATTERN = /^\s*---[^\S\r\n]*\r?\n[\s\S]*?\r?\n[^\S\r\n]*---[^\S\r\n]*(?:\r?\n|$)/
const REMOTE_CSS_URL_PATTERN = /url\s*\(\s*(?!['"]?\s*#)/i
const IMPORT_PATTERN = /@import/i
const IMAGE_SET_PATTERN = /image-set\s*\(/i
const CLICK_STATEMENT_PATTERN = /^\s*click\b/i
const UNSAFE_TAG_PATTERN = /<\s*(?:img|image|svg|link|style|script|iframe|object|embed|video|audio|source|use|feimage|base|meta)\b/i
const TAG_PATTERN = /<[^<>]*>/g
const TAG_SOURCE_ATTRIBUTE_PATTERN = /\b(?:src|href|xlink:href)\s*=/i
const STYLE_STATEMENT_PATTERN = /^\s*(?:style|classDef|linkStyle|class|cssClass|click|rect|box|UpdateElementStyle|UpdateRelStyle|UpdateLayoutConfig)\b/i
const JAVASCRIPT_URL_PATTERN = /javascript:/i
const BRACKET_LABEL_PATTERN = /\[[^[\]]*\]/g
export const BLOCKED_DIAGRAM_MESSAGE = 'Diagram blocked: it references external resources or unsafe markup.'
const LINE_BREAK_PATTERN = /\r\n|[\r\u000b\u000c\u0085\u2028\u2029]/g
const SHAPE_BLOCK_START = '@{'
const SHAPE_BLOCK_KEYS = new Set(['shape', 'label', 'pos', 'w', 'h', 'constraint', 'form', 'animate', 'animation', 'curve', 'ticket', 'assigned', 'priority'])
const REMOTE_VALUE_PATTERN = /^\s*(?:[a-z][a-z0-9+.-]*:|\/\/|\\\\)/i

function normalizeLineBreaks(text: string): string {
    return text.replace(LINE_BREAK_PATTERN, '\n')
}

export type PreparedMermaidSource =
    | { ok: true; text: string }
    | { ok: false; error: string; blocked: true }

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

function splitOutsideQuotes(text: string, separators: string): string[] {
    const parts: string[] = []
    let current = ''
    let quote = ''
    for (let i = 0; i < text.length; i++) {
        const char = text[i]
        if (quote) {
            if (char === '\\') {
                current += char + (text[++i] ?? '')
                continue
            }
            if (char === quote) quote = ''
        } else if (char === '"' || char === "'") {
            quote = char
        } else if (separators.includes(char)) {
            parts.push(current)
            current = ''
            continue
        }
        current += char
    }
    parts.push(current)
    return parts
}

function findBlockEnd(text: string, start: number): number {
    let quote = ''
    for (let i = start; i < text.length; i++) {
        const char = text[i]
        if (quote) {
            if (char === '\\') i++
            else if (char === quote) quote = ''
        } else if (char === '"' || char === "'") {
            quote = char
        } else if (char === '}') {
            return i
        }
    }
    return -1
}

function unquote(value: string): string {
    const trimmed = value.trim()
    const quoted = /^(["'])([\s\S]*)\1$/.exec(trimmed)
    return quoted ? quoted[2] : trimmed
}

function hasUnsafeShapeBlock(text: string): boolean {
    let from = text.indexOf(SHAPE_BLOCK_START)
    while (from !== -1) {
        const end = findBlockEnd(text, from + SHAPE_BLOCK_START.length)
        if (end === -1) return true
        const body = text.slice(from + SHAPE_BLOCK_START.length, end)
        for (const entry of splitOutsideQuotes(body, ',;\n')) {
            if (entry.trim() === '') continue
            const [rawKey, ...rest] = splitOutsideQuotes(entry, ':')
            const key = unquote(rawKey).toLowerCase()
            if (rest.length === 0 || !SHAPE_BLOCK_KEYS.has(key)) return true
            if (key === 'label') continue
            if (rest.length !== 1 || REMOTE_VALUE_PATTERN.test(unquote(rest[0]))) return true
        }
        from = text.indexOf(SHAPE_BLOCK_START, end)
    }
    return false
}

function hasUnsafeStyleContext(text: string): boolean {
    for (const statement of text.split('\n')) {
        const styleLike = statement.split(';').some(part => STYLE_STATEMENT_PATTERN.test(part))
        const scanned = styleLike ? statement : statement.replace(BRACKET_LABEL_PATTERN, '')
        if (REMOTE_CSS_URL_PATTERN.test(scanned) || IMAGE_SET_PATTERN.test(scanned)) return true
        if (styleLike && IMPORT_PATTERN.test(scanned)) return true
        if (statement.split(';').some(part => CLICK_STATEMENT_PATTERN.test(part)) && JAVASCRIPT_URL_PATTERN.test(statement)) return true
    }
    return false
}

function hasUnsafeTag(text: string): boolean {
    if (UNSAFE_TAG_PATTERN.test(text)) return true
    for (const tag of text.match(TAG_PATTERN) ?? []) {
        if (TAG_SOURCE_ATTRIBUTE_PATTERN.test(tag) || REMOTE_CSS_URL_PATTERN.test(tag) || IMPORT_PATTERN.test(tag) || IMAGE_SET_PATTERN.test(tag) || JAVASCRIPT_URL_PATTERN.test(tag)) return true
    }
    return false
}

export function prepareMermaidSource(source: string): PreparedMermaidSource {
    const normalized = normalizeLineBreaks(source)
    const text = stripFrontmatterConfig(normalized.replace(DIRECTIVE_PATTERN, '').replace(UNTERMINATED_DIRECTIVE_PATTERN, '')).trim()
    const decoded = normalizeLineBreaks(decodeEscapes(text))
    if (hasUnsafeStyleContext(decoded) || hasUnsafeTag(decoded) || hasUnsafeShapeBlock(decoded)) {
        return { ok: false, error: BLOCKED_DIAGRAM_MESSAGE, blocked: true }
    }
    return { ok: true, text }
}
