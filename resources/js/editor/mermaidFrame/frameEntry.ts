import mermaid from 'mermaid'
import { startMermaidFrame } from './frameRuntime'
import type { MermaidApi } from '../mermaidCore'

startMermaidFrame(window, mermaid as unknown as MermaidApi)
