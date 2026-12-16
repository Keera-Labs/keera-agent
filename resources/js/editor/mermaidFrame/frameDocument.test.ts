import { describe, expect, it } from 'vitest'
import { buildFrameCsp, buildFrameDocument } from './frameDocument'

describe('frame document', () => {
    it('forbids every network and navigation capability', () => {
        const csp = buildFrameCsp('abc')
        expect(csp).toContain("default-src 'none'")
        expect(csp).toContain("script-src 'nonce-abc'")
        expect(csp).toContain("connect-src 'none'")
        expect(csp).toContain('img-src data:')
        expect(csp).toContain('font-src data:')
        expect(csp).toContain("frame-src 'none'")
        expect(csp).toContain("form-action 'none'")
        expect(csp).toContain("base-uri 'none'")
        expect(csp).not.toMatch(/https?:|\*/)
    })

    it('embeds the script under the nonce without letting it close the script element', () => {
        const html = buildFrameDocument('var a="</script><b>";var c="<!--"', 'abc')
        expect(html).toContain('<script nonce="abc">')
        expect(html.match(/<\/script>/g)).toHaveLength(1)
        expect(html).not.toContain('<!--')
        expect(html).toContain('http-equiv="Content-Security-Policy"')
    })
})
