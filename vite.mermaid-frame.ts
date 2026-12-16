import path from 'node:path'
import type { Plugin } from 'vite'

const VIRTUAL_ID = 'virtual:mermaid-frame-script'
const RESOLVED_ID = `\0${VIRTUAL_ID}`
const FRAME_ENTRY = path.resolve(__dirname, 'resources/js/editor/mermaidFrame/frameEntry.ts')

let bundled: Promise<string> | null = null

async function bundleFrameScript(): Promise<string> {
    const { build } = await import('vite')
    const output = await build({
        configFile: false,
        logLevel: 'silent',
        define: { 'process.env.NODE_ENV': '"production"' },
        build: {
            write: false,
            minify: true,
            lib: { entry: FRAME_ENTRY, formats: ['iife'], name: 'KeeraMermaidFrame' },
            rolldownOptions: { output: { codeSplitting: false } },
        },
    })
    const results = Array.isArray(output) ? output : [output]
    const chunk = results.flatMap(result => ('output' in result ? result.output : [])).find(file => file.type === 'chunk')
    if (!chunk || chunk.type !== 'chunk') throw new Error('mermaid frame bundle produced no chunk')
    return chunk.code
}

export function mermaidFrameScript(): Plugin {
    return {
        name: 'keera-mermaid-frame-script',
        resolveId(id) {
            return id === VIRTUAL_ID ? RESOLVED_ID : null
        },
        async load(id) {
            if (id !== RESOLVED_ID) return null
            bundled ??= bundleFrameScript()
            return `export default ${JSON.stringify(await bundled)}`
        },
    }
}
