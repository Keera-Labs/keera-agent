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
const SHAPE_KEY_PATTERN = /^(?:"([a-z]+)"|'([a-z]+)'|([a-z]+))$/
const LABEL_VALUE_PATTERN = /^(?:"(?:[^"\\]|\\[^"])*"|'[^'"}]*'|[\w .-]+)$/
const PLAIN_VALUE_PATTERN = /^(?:"[\w.-]+"|'[\w.-]+'|[\w.-]+)$/

function normalizeLineBreaks(text: string): string {
    return text.replace(LINE_BREAK_PATTERN, '\n')
}

export type PreparedMermaidSource =
    | { ok: true; text: string }
    | { ok: false; error: string; blocked: true }

function decodeEscapes(text: string): string {
    return text
        .replace(/\\u\{?([0-9a-f]{1,6})\}?/gi, (_m, hex: string) => safeCodePoint(parseInt(hex, 16)))
        .replace(/\\x([0-9a-f]{2})/gi, (_m, hex: string) => safeCodePoint(parseInt(hex, 16)))
        .replace(/\\([0-9a-f]{1,6})\s?/gi, (_m, hex: string) => safeCodePoint(parseInt(hex, 16)))
        .replace(/&#x([0-9a-f]+);?/gi, (_m, hex: string) => safeCodePoint(parseInt(hex, 16)))
        .replace(/&#(\d+);?/g, (_m, dec: string) => safeCodePoint(Number(dec)))
        .replace(/(?<![&\w])#(\d+);/g, (_m, dec: string) => safeCodePoint(Number(dec)))
}

function safeCodePoint(codePoint: number): string {
    return codePoint <= 0x10ffff ? String.fromCodePoint(codePoint) : ''
}

function stripComments(text: string): string {
    return text.replace(/\/\*[\s\S]*?\*\//g, '')
}

function scanVariants(text: string): string[] {
    const decoded = normalizeLineBreaks(decodeEscapes(text))
    return [...new Set([
        text,
        decoded,
        stripComments(text),
        stripComments(decoded),
        normalizeLineBreaks(decodeEscapes(stripComments(text))),
    ])]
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

function findShapeBlockEnd(text: string, start: number): number {
    let inString = false
    for (let i = start; i < text.length; i++) {
        const char = text[i]
        if (char === '"') inString = !inString
        else if (char === '}' && !inString) return i
    }
    return -1
}

function splitShapeEntries(body: string): string[] {
    const entries: string[] = []
    let current = ''
    let inString = false
    for (const char of body) {
        if (char === '"') inString = !inString
        if (!inString && (char === ',' || char === '\n')) {
            entries.push(current)
            current = ''
        } else {
            current += char
        }
    }
    entries.push(current)
    return entries
}

function isSafeShapeEntry(entry: string): boolean {
    const colon = entry.indexOf(':')
    if (colon === -1) return false
    const keyMatch = SHAPE_KEY_PATTERN.exec(entry.slice(0, colon).trim())
    if (!keyMatch) return false
    const key = keyMatch[1] ?? keyMatch[2] ?? keyMatch[3]
    const value = entry.slice(colon + 1).trim()
    if (!SHAPE_BLOCK_KEYS.has(key)) return false
    return key === 'label' ? LABEL_VALUE_PATTERN.test(value) : PLAIN_VALUE_PATTERN.test(value)
}

function hasUnsafeShapeBlock(text: string): boolean {
    let from = text.indexOf(SHAPE_BLOCK_START)
    while (from !== -1) {
        const bodyStart = from + SHAPE_BLOCK_START.length
        const end = findShapeBlockEnd(text, bodyStart)
        if (end === -1) return true
        const entries = splitShapeEntries(text.slice(bodyStart, end))
        if (!entries.every(entry => entry.trim() === '' || isSafeShapeEntry(entry))) return true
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
    const unsafe = scanVariants(text).some(variant => hasUnsafeStyleContext(variant) || hasUnsafeTag(variant) || hasUnsafeShapeBlock(variant))
    if (unsafe) return { ok: false, error: BLOCKED_DIAGRAM_MESSAGE, blocked: true }
    return { ok: true, text }
}
