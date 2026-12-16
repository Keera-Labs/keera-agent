// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
    clearMermaidCache,
    getCachedMermaid,
    mountSanitizedSvg,
    renderMermaidDiagram,
    sanitizeMermaidSvg,
} from './mermaid'

const mermaidMock = vi.hoisted(() => ({
    initialize: vi.fn(),
    render: vi.fn(),
}))

vi.mock('mermaid', () => ({
    default: mermaidMock,
}))

describe('mermaid renderer', () => {
    beforeEach(() => {
        clearMermaidCache()
        mermaidMock.initialize.mockReset()
        mermaidMock.render.mockReset()
    })

    it('initializes with strict security level, renders unique ids, and caches by source and theme', async () => {
        mermaidMock.render.mockImplementation(async (id: string, source: string) => ({
            svg: `<svg id="${id}"><g><text>${source}</text></g></svg>`,
        }))

        const first = await renderMermaidDiagram('graph TD\nA --> B', 'light')
        const cached = await renderMermaidDiagram('graph TD\nA --> B', 'light')
        const dark = await renderMermaidDiagram('graph TD\nA --> B', 'dark')

        expect(first.ok).toBe(true)
        expect(cached).toEqual(first)
        expect(dark.ok).toBe(true)
        expect(mermaidMock.render).toHaveBeenCalledTimes(2)

        const [firstId] = mermaidMock.render.mock.calls[0]
        const [secondId] = mermaidMock.render.mock.calls[1]
        expect(firstId).not.toBe(secondId)

        expect(mermaidMock.initialize).toHaveBeenNthCalledWith(1, expect.objectContaining({
            startOnLoad: false,
            securityLevel: 'strict',
            theme: 'default',
            suppressErrorRendering: true,
        }))
        expect(mermaidMock.initialize).toHaveBeenNthCalledWith(2, expect.objectContaining({
            startOnLoad: false,
            securityLevel: 'strict',
            theme: 'dark',
            suppressErrorRendering: true,
        }))
        expect(getCachedMermaid('graph TD\nA --> B', 'dark')).toEqual(dark)
    })

    it('sanitizes unsafe markup from rendered SVGs while keeping foreignObject labels', () => {
        const malicious = [
            '<svg xmlns="http://www.w3.org/2000/svg">',
            '<script>window.pwned = true</script>',
            '<g onclick="alert(1)"><foreignObject><div><img src="x" onerror="alert(2)"><span>Safe Label</span></div></foreignObject></g>',
            '<a href="javascript:alert(3)"><text>Click</text></a>',
            '</svg>',
        ].join('')

        const sanitized = sanitizeMermaidSvg(malicious)
        const host = document.createElement('div')
        mountSanitizedSvg(host, sanitized)

        expect(host.querySelector('svg')).not.toBeNull()
        expect(host.querySelector('script')).toBeNull()
        expect(host.querySelector('img')).toBeNull()
        expect(host.innerHTML).not.toContain('onerror')
        expect(host.innerHTML).not.toContain('onclick')
        expect(host.innerHTML).not.toContain('javascript:')
        expect(host.textContent).toContain('Safe Label')
    })

    it('mounts wide diagrams at their natural viewBox width instead of shrinking them', () => {
        const host = document.createElement('div')
        mountSanitizedSvg(host, '<svg viewBox="0 0 2400.4 300" width="100%" style="max-width: 2400px"><g/></svg>')

        const svg = host.querySelector('svg')
        expect(svg?.getAttribute('width')).toBe('2401')
        expect(svg?.style.maxWidth).toBe('none')
    })

    it('returns an error result and cleans up stray elements on syntax errors', async () => {
        mermaidMock.render.mockImplementation(async (id: string) => {
            const stray = document.createElement('div')
            stray.id = `d${id}`
            document.body.appendChild(stray)
            throw new Error('Parse error on line 1')
        })

        const result = await renderMermaidDiagram('not valid mermaid', 'light')

        expect(result).toEqual({ ok: false, error: 'Parse error on line 1' })
        expect(document.body.querySelector('[id^="dkeera-mermaid-"]')).toBeNull()
    })
})
