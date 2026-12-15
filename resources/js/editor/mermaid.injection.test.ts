// @vitest-environment jsdom
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { clearMermaidCache, renderMermaidDiagram } from './mermaid'
import { prepareMermaidSource } from './mermaidSource'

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
}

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

    it.each(Object.entries(attacks))('never leaks an external request or style for %s', async (_name, source) => {
        await renderMermaidDiagram(source, 'light')
        await new Promise(resolve => setTimeout(resolve, 0))
        observer.takeRecords()

        expect(requested.filter(url => EXTERNAL.test(url) || /evil/.test(url))).toEqual([])
        expect(appendedCss.filter(css => EXTERNAL.test(css) || /evil/.test(css))).toEqual([])
    })

    it.each(Object.entries(attacks))('returns no external reference in the final svg for %s', async (_name, source) => {
        const result = await renderMermaidDiagram(source, 'dark')
        if (result.ok) {
            expect(result.svg).not.toMatch(/evil\.example/)
            expect(result.svg).not.toMatch(/javascript:/i)
        }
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
        'flowchart LR\n A --> B\n %% @import "x"',
        'flowchart LR\n A["<IMG src=x>"] --> B',
    ])('rejects %j', source => {
        expect(prepareMermaidSource(source).ok).toBe(false)
    })

    it('allows fragment url references and plain text URLs', () => {
        expect(prepareMermaidSource('flowchart LR\n A["see https://example.com"] --> B').ok).toBe(true)
        expect(prepareMermaidSource('flowchart LR\n A --> B\n style A fill:url(#grad)').ok).toBe(true)
    })
})
