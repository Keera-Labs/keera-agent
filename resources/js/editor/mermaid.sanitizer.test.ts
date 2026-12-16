// @vitest-environment jsdom
import { beforeAll, describe, expect, it } from 'vitest'
import { sanitizeMermaidSvg } from './mermaid'
import { loadMermaid } from './mermaidInProcess'

const wrap = (inner: string) => `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">${inner}</svg>`

describe('sanitizeMermaidSvg external resource blocking', () => {
    it.each([
        ['@import url', '<style>@import url(https://evil.test/a.css);.x{fill:red}</style><g/>'],
        ['url() in style element', '<style>.x{background:url(https://evil.test/b.png)}</style><g/>'],
        ['expression() in style element', '<style>.x{width:expression(alert(1))}</style><g/>'],
        ['javascript: in style element', '<style>.x{background:javascript:alert(1)}</style><g/>'],
        ['escaped url in style element', '<style>.x{background:u\\72l(https://evil.test/c.png)}</style><g/>'],
        ['image-set in style element', '<style>.x{background:image-set("https://evil.test/d.png" 1x)}</style><g/>'],
        ['data: url in style element', '<style>.x{background:url(data:image/svg+xml;base64,AAAA)}</style><g/>'],
    ])('drops the whole <style> for %s', (_label, svg) => {
        const out = sanitizeMermaidSvg(wrap(svg))
        expect(out).not.toContain('<style')
        expect(out).not.toContain('evil.test')
        expect(out).not.toContain('@import')
    })

    it.each([
        'background:url(https://evil.test/x)',
        'background:url("//evil.test/x")',
        "fill:red;background:url('https://evil.test/x')",
        'width:expression(alert(1))',
        'background:image-set("https://evil.test/x" 1x)',
    ])('strips style attribute %s', style => {
        const out = sanitizeMermaidSvg(wrap(`<rect width="10" height="10" style="${style.replace(/"/g, '&quot;')}"/>`))
        expect(out).toContain('<rect')
        expect(out).not.toContain('style=')
        expect(out).not.toContain('evil.test')
    })

    it('strips external url() in presentation attributes but keeps fragment references', () => {
        const out = sanitizeMermaidSvg(wrap('<rect fill="url(https://evil.test/g)" stroke="url(#grad)" width="1" height="1"/>'))
        expect(out).not.toContain('evil.test')
        expect(out).toContain('url(#grad)')
    })

    it.each([
        ['image href', '<image href="https://evil.test/x.png" width="10" height="10"/>'],
        ['image xlink:href', '<image xlink:href="https://evil.test/x.png" width="10" height="10"/>'],
        ['image protocol-relative', '<image href="//evil.test/x.png" width="10" height="10"/>'],
        ['image data uri', '<image href="data:image/png;base64,AAAA" width="10" height="10"/>'],
        ['use external fragment', '<use href="https://evil.test#a"/>'],
        ['use xlink external fragment', '<use xlink:href="https://evil.test#a"/>'],
        ['use protocol-relative', '<use href="//evil.test#a"/>'],
        ['use javascript', '<use href="javascript:alert(1)"/>'],
        ['anchor javascript', '<a href="javascript:alert(1)"><text>x</text></a>'],
        ['anchor xlink javascript', '<a xlink:href="javascript:alert(1)"><text>x</text></a>'],
        ['anchor http', '<a href="http://evil.test"><text>x</text></a>'],
        ['feImage', '<filter id="f"><feImage href="https://evil.test/x.png"/></filter>'],
    ])('removes the reference attribute for %s', (_label, inner) => {
        const out = sanitizeMermaidSvg(wrap(inner))
        expect(out).not.toMatch(/evil\.test/)
        expect(out).not.toMatch(/javascript:/i)
        expect(out).not.toMatch(/data:image/)
        expect(out).not.toMatch(/\bhref=/)
    })

    it('keeps same-document fragment references', () => {
        const out = sanitizeMermaidSvg(wrap('<a href="#section"><text>jump</text></a>'))
        expect(out).toContain('href="#section"')
    })

    it('removes scripts, event handlers and animation elements', () => {
        const out = sanitizeMermaidSvg(wrap([
            '<script>window.pwned = 1</script>',
            '<rect onload="alert(1)" onclick="alert(2)" width="1" height="1"/>',
            '<foreignObject><div><img src="x" onerror="alert(3)"><span>Label</span></div></foreignObject>',
            '<a href="#x"><animate attributeName="href" to="https://evil.test"/></a>',
            '<set attributeName="href" to="https://evil.test"/>',
        ].join('')))
        expect(out).not.toMatch(/<script|onload|onclick|onerror|<img|<animate|<set|evil\.test/i)
        expect(out).toContain('Label')
    })

    it('keeps harmless internal styles and inline styling', () => {
        const out = sanitizeMermaidSvg(wrap('<style>#m{font-family:sans-serif;fill:#333}#m .node rect{fill:#ececff;stroke:#9370db}#m marker{fill:#333}</style><rect style="fill:#f9f;stroke:#333;stroke-width:4px" width="1" height="1"/>'))
        expect(out).toContain('<style')
        expect(out).toContain('#ececff')
        expect(out).toContain('fill:#f9f')
    })
})

describe('sanitizeMermaidSvg on real Mermaid output', () => {
    const diagrams: Record<string, string> = {
        flowchart: 'graph TD\n  A[Start] --> B{Ok?}\n  B -->|yes| C[Finish]\n  style A fill:#f9f,stroke:#333,stroke-width:4px',
        sequence: 'sequenceDiagram\n  Alice->>Bob: Hello Bob\n  Bob-->>Alice: Hi Alice',
        class: 'classDiagram\n  Animal <|-- Dog\n  Animal : +int age',
        gantt: 'gantt\n  dateFormat YYYY-MM-DD\n  section Work\n  Build :a1, 2024-01-01, 3d',
    }

    beforeAll(() => {
        const proto = SVGElement.prototype as unknown as Record<string, unknown>
        proto.getBBox = () => ({ x: 0, y: 0, width: 80, height: 20 })
        proto.getComputedTextLength = () => 50
    })

    describe.each(['default', 'dark'] as const)('%s theme', theme => {
        it.each(Object.entries(diagrams))('keeps the %s diagram intact', async (name, source) => {
            const mermaid = await loadMermaid()
            mermaid.initialize({ startOnLoad: false, securityLevel: 'strict', theme })
            const { svg } = await mermaid.render(`real-${theme}-${name}`, source)

            const out = sanitizeMermaidSvg(svg)
            const before = new DOMParser().parseFromString(svg, 'text/html')
            const after = new DOMParser().parseFromString(out, 'text/html')

            expect(after.querySelectorAll('style')).toHaveLength(before.querySelectorAll('style').length)
            expect(after.querySelector('style')?.textContent).toBe(before.querySelector('style')?.textContent)
            expect(after.querySelectorAll('foreignObject, foreignobject')).toHaveLength(before.querySelectorAll('foreignObject, foreignobject').length)
            expect(after.querySelectorAll('[fill]')).toHaveLength(before.querySelectorAll('[fill]').length)
            expect(after.querySelectorAll('[style]')).toHaveLength(before.querySelectorAll('[style]').length)
            expect(after.body.textContent).toBe(before.body.textContent)
            expect(out.match(/url\(#[^)]+\)/g)?.length ?? 0).toBe(svg.match(/url\(#[^)]+\)/g)?.length ?? 0)
        })
    })
})
