import { setMermaidTransport } from '@/editor/mermaid'
import { inProcessTransport } from '@/editor/mermaidInProcess'

setMermaidTransport(inProcessTransport)
