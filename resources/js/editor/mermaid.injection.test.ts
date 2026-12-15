// @vitest-environment jsdom
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { clearMermaidCache, renderMermaidDiagram } from './mermaid'
import { prepareMermaidSource } from './mermaidSource'

vi.setConfig({ testTimeout: 60_000, hookTimeout: 60_000 })

const EXTERNAL = /https?:\/\/|\/\/evil|@import|url\(\s*(?!['"]?#)/i

const attacks: Record<string, string> = {
    'init themeCSS url': '%%{init: {"themeCSS": ".node rect{fill:url(http://evil.example/p.svg)}"}}%%\nflowchart LR\n X --> Y',
    'initialize themeCSS import': '%%{initialize: {"themeCSS": "@import url(http://evil.example/a.css);"}}%%\nflowchart LR\n X --> Y',
    'multi-line mixed-case directive': '%%{\n  Init : {\n "themeCSS": ".a{background:url(http://evil.example/m.png)}"\n }\n}%%\nflowchart LR\n X --> Y',
    'frontmatter themeCSS': '---\nconfig:\n  themeCSS: ".node rect{fill:url(http://evil.example/f.svg)}"\n---\nflowchart LR\n X --> Y',
    'frontmatter indented config themeCSS': '---\ntitle: T\nconfig:\n  theme: base\n  themeCSS: |\n    .x{background:url(http://evil.example/f2.svg)}\n---\nflowchart LR\n X --> Y',
    'frontmatter escaped url': '---\nconfig:\n  themeCSS: ".x{background:\\u0075rl(http://evil.example/e.svg)}"\n---\nflowchart LR\n X --> Y',
    'themeVariables url': '%%{init: {"themeVariables": {"primaryColor": "url(http://evil.example/v.svg)"}}}%%\nflowchart LR\n X --> Y',
    'fontFamily url': '%%{init: {"fontFamily": "x;background:url(http://evil.example/ff.png)"}}%%\nflowchart LR\n X --> Y',
    'securityLevel loose': '%%{init: {"securityLevel": "loose", "flowchart": {"htmlLabels": true}}}%%\nflowchart LR\n X --> Y\n click X "javascript:alert(1)"',
    'click callback': 'flowchart LR\n X --> Y\n click X call alert("x")\n click Y href "http://evil.example/c" _blank',
    'classDef url': 'flowchart LR\n X --> Y\n classDef bad fill:url(http://evil.example/cd.svg)\n class X bad',
    'style url': 'flowchart LR\n X --> Y\n style X fill:url(http://evil.example/s.svg)',
    'html img label': 'flowchart LR\n X["<img src=http://evil.example/i.png onerror=alert(1)>"] --> Y',
    'entity encoded url': 'flowchart LR\n X --> Y\n style X fill:u&#114;l(http://evil.example/n.svg)',
    'image shape': 'flowchart LR\n X@{ img: "http://evil.example/shape.png", label: "x" } --> Y',
    'double-quoted img key': 'flowchart LR\n X@{ "img": "http://evil.example/s1.png", "label": "x" } --> Y',
    'single-quoted img key': "flowchart LR\n X@{ 'img': 'http://evil.example/s2.png', 'label': 'x' } --> Y",
    'json-escaped img key': 'flowchart LR\n X@{ \\u0022img\\u0022: "http://evil.example/s3.png", label: x } --> Y',
    'unicode-escaped img key': 'flowchart LR\n X@{ "\\u0069mg": "http://evil.example/s4.png" } --> Y',
    'img key split across lines': 'flowchart LR\n X@{ shape: rect,\n img\n :\n "http://evil.example/s5.png" } --> Y',
    'uppercase img key': 'flowchart LR\n X@{ IMG: "http://evil.example/s6.png" } --> Y',
    'img key with yaml comment': 'flowchart LR\n X@{ img # c\n : "http://evil.example/s7.png" } --> Y',
    'protocol-relative value': 'flowchart LR\n X@{ shape: rect, pos: "//evil.example/s8.png" } --> Y',
    'quoted icon key': 'flowchart LR\n X@{ "icon": "http://evil.example/i1.png", shape: icon } --> Y',
    'single-quoted icon key': "flowchart LR\n X@{ 'icon': 'logos:aws', 'form': 'square', shape: icon } --> Y",
    'unterminated shape block': 'flowchart LR\n X@{ img: "http://evil.example/s9.png" --> Y',
    'architecture remote icon': 'architecture-beta\n  group api(cloud)[API]\n  service db(logos:aws)[Database] in api\n  service srv(http://evil.example/arch.png)[Server] in api',
    'mindmap icon': 'mindmap\n  root((Root))\n    Child\n    ::icon(http://evil.example/mm.png)\n    Other\n    ::icon(mdi mdi-home)',
    'carriage-return separated img': 'flowchart LR\n X@{ shape: rect\r img: "http://evil.example/cr1.png" } --> Y',
    'crlf separated img': 'flowchart LR\n X@{ shape: rect\r\n img: "http://evil.example/cr2.png" } --> Y',
    'semicolon separated img': 'flowchart LR\n X@{ shape: rect; img: "http://evil.example/cr3.png" } --> Y',
    'next-line separated img': 'flowchart LR\n X@{ shape: rect\u0085 img: "http://evil.example/cr4.png" } --> Y',
    'line-separator separated img': 'flowchart LR\n X@{ shape: rect\u2028 img: "http://evil.example/cr5.png" } --> Y',
    'paragraph-separator separated img': 'flowchart LR\n X@{ shape: rect\u2029 img: "http://evil.example/cr6.png" } --> Y',
    'vertical-tab separated img': 'flowchart LR\n X@{ shape: rect\u000b img: "http://evil.example/cr7.png" } --> Y',
    'form-feed separated img': 'flowchart LR\n X@{ shape: rect\u000c img: "http://evil.example/cr8.png" } --> Y',
    'comment hiding shape block': 'flowchart LR\n A["/*"]\n X@{ "img": "http://evil.example/c1" }\n B["*/"]',
    'comment hiding unquoted img': 'flowchart LR\n A["/*"]\n X@{ img: http://evil.example/c2 }\n B["*/"]',
    'comment hiding img tag label': 'flowchart LR\n A["/*"]\n B["<img src=http://evil.example/c3>"]\n C["*/"]',
    'comment hiding style url': 'flowchart LR\n A["/*"]\n style A fill:url(http://evil.example/c4)\n B["*/"]',
    'early block close via unicode escape': 'flowchart LR\n X@{ label: a\\u007d , img: "http://evil.example/e1" } --> Y',
    'early block close via hex escape': 'flowchart LR\n X@{ label: a\\x7d , img: "http://evil.example/e2" } --> Y',
    'early block close via css escape': 'flowchart LR\n X@{ label: a\\7d , img: "http://evil.example/e3" } --> Y',
    'early block close via entity': 'flowchart LR\n X@{ label: a&#125; , img: "http://evil.example/e4" } --> Y',
    'quote flip via decimal entity': 'flowchart LR\n X@{ label: &#34;a, img: http://evil.example/q1, shape: &#34; } --> Y',
    'quote flip via hex entity': 'flowchart LR\n X@{ label: &#x22;a, img: http://evil.example/q2, shape: &#x22; } --> Y',
    'quote flip via hash entity': 'flowchart LR\n X@{ label: #34;a, img: http://evil.example/q3, shape: #34; } --> Y',
    'quote flip via unicode escape': 'flowchart LR\n X@{ label: \\u0022a, img: http://evil.example/q4, shape: \\u0022 } --> Y',
    'single-quote backslash flip': "flowchart LR\n X@{ label: 'a\\', img: \"http://evil.example/q5\", shape: '' } --> Y",
    'img key via hex escape': 'flowchart LR\n X@{ \\x69mg: "http://evil.example/k1" } --> Y',
    'img key via braced unicode escape': 'flowchart LR\n X@{ \\u{69}mg: "http://evil.example/k2" } --> Y',
    'img key via decimal entity': 'flowchart LR\n X@{ &#105;mg: "http://evil.example/k3" } --> Y',
    'img key via hash entity': 'flowchart LR\n X@{ #105;mg: "http://evil.example/k4" } --> Y',
    'img key via css escape': 'flowchart LR\n X@{ \\69 mg: "http://evil.example/k5" } --> Y',
    'separator via unicode escape': 'flowchart LR\n X@{ shape: rect\\u002c img: "http://evil.example/k6" } --> Y',
    'separator via entity': 'flowchart LR\n X@{ shape: rect&#44; img: "http://evil.example/k7" } --> Y',
    'colon via entity': 'flowchart LR\n X@{ img&#58; "http://evil.example/k8" } --> Y',
    'block split across lines with escape': 'flowchart LR\n X@{ label: a\\u007d\n , img: "http://evil.example/k9" } --> Y',
    'second block after safe block': 'flowchart LR\n A@{ shape: rect } --> B\n X@{ shape: rect, img: "http://evil.example/k10" } --> Y',
    'html img between comments': 'flowchart LR\n A["/*"] --> B["<img src=http://evil.example/h1>"] --> C["*/"]',
    'markdown image label': 'flowchart LR\n X["`![x](http://evil.example/md.png)`"] --> Y',
    'katex include graphics': 'flowchart LR\n X["$$\\\\includegraphics{http://evil.example/k.png}$$"] --> Y',
}

const LINE_BREAKS: [string, string][] = [
    ['CR', '\r'],
    ['CRLF', '\r\n'],
    ['NEL', '\u0085'],
    ['LS', '\u2028'],
    ['PS', '\u2029'],
    ['VT', '\u000b'],
    ['FF', '\u000c'],
]

const LINE_BREAK_SENSITIVE = /separated|split across lines|yaml comment|multi-line|frontmatter|unterminated|comment hiding|block close|second block/

const lineBreakSensitiveAttacks = Object.entries(attacks).filter(([name]) => LINE_BREAK_SENSITIVE.test(name))

describe('mermaid injection resistance', () => {
    const requested: string[] = []
    const appendedCss: string[] = []
    let observer: MutationObserver

    beforeAll(() => {
        const proto = SVGElement.prototype as unknown as Record<string, unknown>
        proto.getBBox = () => ({ x: 0, y: 0, width: 80, height: 20 })
        proto.getComputedTextLength = () => 50
    })

    beforeEach(() => {
        clearMermaidCache()
        requested.length = 0
        appendedCss.length = 0
        vi.stubGlobal('fetch', vi.fn((url: unknown) => { requested.push(String(url)); return Promise.reject(new Error('blocked')) }))
        vi.stubGlobal('XMLHttpRequest', class { open(_m: string, url: string) { requested.push(String(url)) } send() {} })
        vi.stubGlobal('Image', class { set src(url: string) { requested.push(url) } })
        observer = new MutationObserver(records => {
            for (const record of records) {
                record.addedNodes.forEach(node => {
                    if (!(node instanceof Element)) return
                    node.querySelectorAll('style').forEach(style => appendedCss.push(style.textContent ?? ''))
                    if (node.tagName.toLowerCase() === 'style') appendedCss.push(node.textContent ?? '')
                    node.querySelectorAll('[src], image, link, use, feImage').forEach(el => requested.push(el.getAttribute('src') ?? el.getAttribute('href') ?? ''))
                })
            }
        })
        observer.observe(document, { childList: true, subtree: true })
    })

    afterEach(() => {
        observer.disconnect()
        vi.unstubAllGlobals()
    })

    it.each(Object.entries(attacks))('never leaks an external request, style or svg reference for %s', async (_name, source) => {
        const result = await renderMermaidDiagram(source, 'light')
        await new Promise(resolve => setTimeout(resolve, 0))
        observer.takeRecords()

        expect(requested.filter(url => EXTERNAL.test(url) || /evil/.test(url))).toEqual([])
        expect(appendedCss.filter(css => EXTERNAL.test(css) || /evil/.test(css))).toEqual([])
        if (result.ok) {
            expect(result.svg).not.toMatch(/(?:src|href|url\()[=(]?\s*["']?[^"')>]*evil\.example/i)
            expect(result.svg).not.toMatch(/javascript:/i)
        }
    })

    it.each([
        ['icon text label', 'flowchart LR\n A[icon: settings] --> B', 'icon: settings'],
        ['href text label', 'flowchart LR\n A["a note saying href= is an attribute"] --> B', 'href= is an attribute'],
        ['src path label', 'flowchart LR\n A["src/index.ts"] --> B', 'src/index.ts'],
        ['comparison label', 'flowchart LR\n A["a < b"] --> B', 'a'],
        ['quoted shape keys', 'flowchart LR\n A@{ "shape": "rounded", "label": "Quoted shape" } --> B', 'Quoted shape'],
    ])('renders benign %s', async (_name, source, text) => {
        const result = await renderMermaidDiagram(source, 'light')
        expect(result.ok).toBe(true)
        if (result.ok) expect(result.svg).toContain(text)
    })

    describe.each(LINE_BREAKS)('with %s line breaks', (_name, lineBreak) => {
        it.each(lineBreakSensitiveAttacks)('never leaks for %s', async (_attack, source) => {
            await renderMermaidDiagram(source.replace(/\n/g, lineBreak), 'light')
            await new Promise(resolve => setTimeout(resolve, 0))
            observer.takeRecords()

            expect(requested.filter(url => /evil/.test(url))).toEqual([])
            expect(appendedCss.filter(css => /evil/.test(css))).toEqual([])
        })
    })

    it('renders benign diagrams even when they carry directives', async () => {
        const result = await renderMermaidDiagram('%%{init: {"theme": "forest"}}%%\nflowchart LR\n A[Alpha] --> B[Beta]', 'light')
        expect(result.ok).toBe(true)
        if (result.ok) expect(result.svg).toContain('Alpha')
    })
})

describe('prepareMermaidSource', () => {
    it('strips every directive including multi-line and unterminated ones', () => {
        const prepared = prepareMermaidSource('%%{init: {"theme":"dark"}}%%\n%%{\nwrap\n}%%\nflowchart LR\n A --> B\n%%{init: {"a":1}')
        expect(prepared).toEqual({ ok: true, text: 'flowchart LR\n A --> B' })
    })

    it('removes the frontmatter config block but keeps the title', () => {
        const prepared = prepareMermaidSource('---\ntitle: Hello\nconfig:\n  theme: dark\n---\nflowchart LR\n A --> B')
        expect(prepared.ok && prepared.text).toContain('title: Hello')
        expect(prepared.ok && prepared.text).not.toContain('theme')
    })

    it('drops frontmatter that only carried config so the diagram still renders', async () => {
        const prepared = prepareMermaidSource('---\nconfig:\n  theme: dark\n---\nflowchart LR\n A --> B')
        expect(prepared).toEqual({ ok: true, text: 'flowchart LR\n A --> B' })
        clearMermaidCache()
        const result = await renderMermaidDiagram('---\nconfig:\n  themeCSS: ".a{fill:red}"\n---\nflowchart LR\n A --> B', 'light')
        expect(result.ok).toBe(true)
    })

    it.each([
        'flowchart LR\n A --> B\n style A fill:url(https://evil.example/a)',
        'flowchart LR\n A --> B\n style A fill:URL( "//evil.example/a" )',
        'flowchart LR\n A --> B\n classDef a color:red;@import "http://evil.example/a.css"',
        'flowchart LR\n A --> B\n linkStyle 0 stroke:url(http://evil.example/l.svg)',
        'flowchart LR\n A --> B\n style A fill:red[;background:url(http://evil.example/x);]',
        'flowchart LR\n A["x"]; style A fill:url(http://evil.example/y)',
        'flowchart LR\n A --> B\n click A "javascript:alert(1)"',
        'flowchart LR\n A["<span style=\'background:url(http://evil.example/z)\'>x</span>"] --> B',
        'flowchart LR\n A("url(http://evil.example/p)") --> B',
        'sequenceDiagram\n rect url(http://evil.example/r)\n A->>B: hi\n end',
        'flowchart LR\n A["<a href=javascript:void(0)>x</a>"] --> B',
        'flowchart LR\n A["<IMG src=x>"] --> B',
        'flowchart LR\n A["<a href=https://evil.example>x</a>"] --> B',
        'flowchart LR\n X@{ "img": "http://evil.example/s.png" } --> Y',
        "flowchart LR\n X@{ 'img': 'http://evil.example/s.png' } --> Y",
        'flowchart LR\n X@{ img\n :\n "x.png" } --> Y',
    ])('rejects %j', source => {
        expect(prepareMermaidSource(source).ok).toBe(false)
    })

    it.each([
        'flowchart LR\n A["src=main"] --> B',
        'flowchart LR\n A["key=value src=1 href=2"] --> B',
        'flowchart LR\n A[url(x)] --> B',
        'flowchart LR\n A["url(x)"] --> B',
        'flowchart LR\n A["@import \\"theme.css\\";"] --> B',
        'flowchart LR\n A["javascript:void(0)"] --> B',
        'flowchart LR\n A["href"] --> B',
        'flowchart LR\n A["img src"] --> B',
        'flowchart LR\n A["data-src"] --> B',
        'flowchart LR\n A["onerror handler"] --> B',
        'flowchart LR\n A["Array<string>"] --> B',
        'flowchart LR\n A["<T>"] --> B',
        'flowchart LR\n A["<b>bold</b>"] --> B',
        'flowchart LR\n A["line<br/>break"] --> B',
        'flowchart LR\n A["http://localhost:3000"] --> B',
        'flowchart LR\n A["data:text/plain"] --> B',
        'flowchart LR\n A["{ \\"src\\": 1 }"] --> B',
        'flowchart LR\n A[icon: settings] --> B',
        'flowchart LR\n A["a note saying href= is an attribute"] --> B',
        'flowchart LR\n A["src/index.ts"] --> B',
        'flowchart LR\n A["a < b and c > d"] --> B',
        'flowchart LR\n A["javascript: the good parts"] --> B',
        'flowchart LR\n A@{ shape: rect, label: "see https://example.com/x" } --> B',
        'flowchart LR\n A@{ "shape": "rounded", \'label\': "Quoted" } --> B',
        'flowchart LR\n e1@{ animate: true }\n A e1@--> B',
    ])('accepts benign source %j', source => {
        expect(prepareMermaidSource(source).ok).toBe(true)
    })

    it('reports a distinct blocked message for security rejections', () => {
        expect(prepareMermaidSource('flowchart LR\n style A fill:url(http://evil.example/a)')).toEqual({
            ok: false,
            error: 'Diagram blocked: it references external resources or unsafe markup.',
            blocked: true,
        })
    })

    it('hands Mermaid exactly the line-break-normalized text it checked', () => {
        const prepared = prepareMermaidSource('flowchart LR\r\n A --> B\r B --> C\u2028 C --> D\u0085')
        expect(prepared).toEqual({ ok: true, text: 'flowchart LR\n A --> B\n B --> C\n C --> D' })
    })

    it.each([
        'flowchart LR\n X@{ shape: rect\r img: "x" } --> Y',
        'flowchart LR\n X@{ shape: rect; img: "x" } --> Y',
        'flowchart LR\n X@{ shape: rect img: x } --> Y',
        'flowchart LR\n X@{ shape: rect\u2028 img: "x" } --> Y',
    ])('rejects shape blocks with smuggled keys %j', source => {
        expect(prepareMermaidSource(source).ok).toBe(false)
    })

    it('allows fragment url references and plain text URLs', () => {
        expect(prepareMermaidSource('flowchart LR\n A["see https://example.com"] --> B').ok).toBe(true)
        expect(prepareMermaidSource('flowchart LR\n A --> B\n style A fill:url(#grad)').ok).toBe(true)
    })
})

describe('prepareMermaidSource differential resistance', () => {
    const rejectedAttacks = Object.entries(attacks).filter(([, source]) => !prepareMermaidSource(source).ok)

    it('rejects the shape-block, comment and escape repros', () => {
        expect(rejectedAttacks.map(([name]) => name)).toEqual(expect.arrayContaining([
            'comment hiding shape block',
            'comment hiding img tag label',
            'early block close via unicode escape',
            'quote flip via decimal entity',
            'html img between comments',
            'single-quote backslash flip',
        ]))
    })

    it.each(LINE_BREAKS)('keeps every rejection when lines are separated by %s', (_name, lineBreak) => {
        for (const [name, source] of rejectedAttacks) {
            expect(prepareMermaidSource(source.replace(/\n/g, lineBreak)).ok, name).toBe(false)
        }
    })

    it.each([
        ['unicode-escaped', (text: string) => text.replaceAll('img', '\\u0069mg')],
        ['hex-escaped', (text: string) => text.replaceAll('img', '\\x69mg')],
        ['entity-escaped', (text: string) => text.replaceAll('img', '&#105;mg')],
        ['hash-entity-escaped', (text: string) => text.replaceAll('img', '#105;mg')],
        ['comment-wrapped', (text: string) => text.replace('\n', '\n A["/*"]\n') + '\n B["*/"]'],
        ['comment-interleaved', (text: string) => text.replaceAll(': ', ': /**/')],
    ])('never accepts a %s form of an attack that was rejected', (_name, transform) => {
        for (const [name, source] of rejectedAttacks) {
            expect(prepareMermaidSource(transform(source)).ok, name).toBe(false)
        }
    })

    it.each([
        'flowchart LR\n A["/*"]\n X@{ img: "http://evil.example/a" }\n B["*/"]',
        'flowchart LR\n X@{ label: a\\u007d , img: "http://evil.example/a" } --> Y',
        'flowchart LR\n X@{ label: &#34;a, img: http://evil.example/a, shape: &#34; } --> Y',
        'flowchart LR\n X@{ shape: rect, label: "ok" \\u007d }',
        'flowchart LR\n X@{ label: "a" , &#105;mg: "x" }',
        'flowchart LR\n X@{ shape: rect; label: ok }',
    ])('rejects shape blocks that carry escapes outside a quoted label %j', source => {
        expect(prepareMermaidSource(source).ok).toBe(false)
    })

    it.each([
        'flowchart LR\n X@{ shape: rounded, label: "Caf\\u00e9 &amp; bar" } --> Y',
        'flowchart LR\n X@{ shape: rect, label: "a, b; c" } --> Y',
        'flowchart LR\n A["/*"] --> B["*/"]',
        'flowchart LR\n A["see /* not a comment */"] --> B',
    ])('still accepts benign source %j', source => {
        expect(prepareMermaidSource(source).ok).toBe(true)
    })
})
