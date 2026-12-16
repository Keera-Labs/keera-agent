// @vitest-environment jsdom
import { describe, expect, it } from 'vitest'
import { loadMermaid } from './mermaidInProcess'

describe('mermaid real library integration', () => {
    it('dynamically loads mermaid and parses valid diagrams while rejecting invalid ones', async () => {
        const mermaid = await loadMermaid() as unknown as {
            initialize: (config: Record<string, unknown>) => void
            parse: (text: string) => Promise<unknown>
        }

        mermaid.initialize({ startOnLoad: false, securityLevel: 'strict' })

        await expect(mermaid.parse('graph TD\n  A[Start] --> B[End]')).resolves.toBeTruthy()
        await expect(mermaid.parse('graph TD\n  A --> -->')).rejects.toThrow()
    })
})
