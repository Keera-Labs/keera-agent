export type KeybindingActionId =
    | 'palette'
    | 'settings'
    | 'files'
    | 'left'
    | 'right'
    | 'inbox'
    | 'tasks'
    | 'newAgent'
    | 'newTask'
    | 'send'
    | 'stop'
    | 'plan'
    | 'jump'
    | 'next'
    | 'prev'
    | 'changes'
    | 'explorer'
    | 'term'
    | 'cmds'
    | 'wt'
    | 'nextChange'
    | 'prevChange'
    | 'sendSel'
    | 'openFile'

export interface KeybindingAction {
    id: KeybindingActionId
    label: string
    defaultBinding: string
    group: string
}

export interface KeybindingGroup {
    id: string
    title: string
    items: KeybindingAction[]
}

export const KEYBINDING_GROUPS: KeybindingGroup[] = [
    {
        id: 'general',
        title: 'GENERAL',
        items: [
            { id: 'palette', label: 'Command palette', defaultBinding: '⌘ K', group: 'GENERAL' },
            { id: 'settings', label: 'Open settings', defaultBinding: '⌘ ,', group: 'GENERAL' },
            { id: 'files', label: 'Go to file', defaultBinding: '⌘ P', group: 'GENERAL' },
            { id: 'left', label: 'Toggle sidebar', defaultBinding: '⌘ B', group: 'GENERAL' },
            { id: 'right', label: 'Toggle right panel', defaultBinding: '⌥ ⌘ B', group: 'GENERAL' },
            { id: 'inbox', label: 'Open Inbox', defaultBinding: '⌘ I', group: 'GENERAL' },
            { id: 'tasks', label: 'Open Tasks', defaultBinding: '⌘ ⇧ T', group: 'GENERAL' },
        ],
    },
    {
        id: 'agents',
        title: 'AGENTS',
        items: [
            { id: 'newAgent', label: 'New agent', defaultBinding: '⌘ N', group: 'AGENTS' },
            { id: 'newTask', label: 'New task', defaultBinding: '⌘ ⇧ N', group: 'AGENTS' },
            { id: 'send', label: 'Send message', defaultBinding: '⌘ ↵', group: 'AGENTS' },
            { id: 'stop', label: 'Stop agent', defaultBinding: '⌘ .', group: 'AGENTS' },
            { id: 'plan', label: 'Toggle plan mode', defaultBinding: '⇧ Tab', group: 'AGENTS' },
            { id: 'jump', label: 'Go to agent 1–9', defaultBinding: '⌘ 1…9', group: 'AGENTS' },
            { id: 'next', label: 'Next agent', defaultBinding: '⌃ Tab', group: 'AGENTS' },
            { id: 'prev', label: 'Previous agent', defaultBinding: '⌃ ⇧ Tab', group: 'AGENTS' },
        ],
    },
    {
        id: 'right-panel',
        title: 'RIGHT PANEL',
        items: [
            { id: 'changes', label: 'Changes', defaultBinding: '⌘ ⇧ G', group: 'RIGHT PANEL' },
            { id: 'explorer', label: 'Files', defaultBinding: '⌘ ⇧ E', group: 'RIGHT PANEL' },
            { id: 'term', label: 'Terminal', defaultBinding: '⌃ `', group: 'RIGHT PANEL' },
            { id: 'cmds', label: 'Run a saved command', defaultBinding: '⌘ ⇧ R', group: 'RIGHT PANEL' },
            { id: 'wt', label: 'Worktrees', defaultBinding: '⌥ ⌘ W', group: 'RIGHT PANEL' },
        ],
    },
    {
        id: 'diff',
        title: 'DIFF',
        items: [
            { id: 'nextChange', label: 'Next change', defaultBinding: '⌥ ↓', group: 'DIFF' },
            { id: 'prevChange', label: 'Previous change', defaultBinding: '⌥ ↑', group: 'DIFF' },
            { id: 'sendSel', label: 'Send selection to agent', defaultBinding: '⌘ L', group: 'DIFF' },
            { id: 'openFile', label: 'Open file in editor', defaultBinding: '⌘ ↓', group: 'DIFF' },
        ],
    },
]

export const ALL_KEYBINDING_ACTIONS: KeybindingAction[] = KEYBINDING_GROUPS.flatMap(g => g.items)

export const DEFAULT_KEYBINDING_BY_ID: Record<KeybindingActionId, string> = Object.fromEntries(
    ALL_KEYBINDING_ACTIONS.map(action => [action.id, action.defaultBinding]),
) as Record<KeybindingActionId, string>

export const KEYBINDING_LABEL_BY_ID: Record<KeybindingActionId, string> = Object.fromEntries(
    ALL_KEYBINDING_ACTIONS.map(action => [action.id, action.label]),
) as Record<KeybindingActionId, string>

export function isKeybindingActionId(id: string): id is KeybindingActionId {
    return Object.prototype.hasOwnProperty.call(DEFAULT_KEYBINDING_BY_ID, id)
}

export function sanitizeOverrides(
    raw: Record<string, unknown> | null | undefined,
): Record<string, string> {
    if (!raw || typeof raw !== 'object') return {}
    const cleaned: Record<string, string> = {}
    for (const [id, value] of Object.entries(raw)) {
        if (!isKeybindingActionId(id) || typeof value !== 'string') continue
        const trimmed = value.trim()
        if (!trimmed || trimmed === DEFAULT_KEYBINDING_BY_ID[id]) continue
        cleaned[id] = trimmed
    }
    return cleaned
}

export function canonicalizeOverrides(overrides: Record<string, string>): Record<string, string> {
    const cleaned = sanitizeOverrides(overrides)
    return Object.fromEntries(Object.entries(cleaned).sort(([a], [b]) => a.localeCompare(b)))
}

const KEY_TO_TOKEN: Record<string, string> = {
    Enter: '↵',
    ArrowUp: '↑',
    ArrowDown: '↓',
    ArrowLeft: '←',
    ArrowRight: '→',
    ' ': 'Space',
    Tab: 'Tab',
    Backspace: '⌫',
}

const IGNORED_RECORD_KEYS = new Set(['Meta', 'Shift', 'Alt', 'Control', 'Escape'])

export function eventToKeybinding(event: KeyboardEvent): string | null {
    if (IGNORED_RECORD_KEYS.has(event.key)) return null
    const parts: string[] = []
    if (event.ctrlKey) parts.push('⌃')
    if (event.altKey) parts.push('⌥')
    if (event.shiftKey) parts.push('⇧')
    if (event.metaKey) parts.push('⌘')
    const mapped = KEY_TO_TOKEN[event.key]
        ?? (event.key.length === 1 ? event.key.toUpperCase() : event.key)
    parts.push(mapped)
    return parts.join(' ')
}

function matchesKeyToken(eventKey: string, token: string): boolean {
    if (token === '1…9') return /^[1-9]$/.test(eventKey)
    if (token === '↵') return eventKey === 'Enter'
    if (token === '↑') return eventKey === 'ArrowUp'
    if (token === '↓') return eventKey === 'ArrowDown'
    if (token === '←') return eventKey === 'ArrowLeft'
    if (token === '→') return eventKey === 'ArrowRight'
    if (token === 'Space') return eventKey === ' '
    if (token === 'Tab') return eventKey === 'Tab'
    if (token === '⌫') return eventKey === 'Backspace'
    if (token.length === 1 && /^[A-Z]$/.test(token)) {
        return eventKey.length === 1 && eventKey.toUpperCase() === token
    }
    return eventKey === token
}

export function matchesKeybinding(event: KeyboardEvent, binding: string): boolean {
    const tokens = binding.trim().split(/\s+/).filter(Boolean)
    if (tokens.length === 0) return false
    const keyToken = tokens[tokens.length - 1]
    const modifiers = new Set(tokens.slice(0, -1))

    const hasCtrl = modifiers.has('⌃')
    const hasAlt = modifiers.has('⌥')
    const hasShift = modifiers.has('⇧')
    const hasMeta = modifiers.has('⌘')

    if (event.altKey !== hasAlt || event.shiftKey !== hasShift) return false

    if (hasCtrl && hasMeta) {
        if (!event.ctrlKey || !event.metaKey) return false
    } else if (hasCtrl) {
        if (!event.ctrlKey || event.metaKey) return false
    } else if (hasMeta) {
        const primaryPressed = event.metaKey || event.ctrlKey
        if (!primaryPressed || (event.metaKey && event.ctrlKey)) return false
    } else {
        if (event.ctrlKey || event.metaKey) return false
    }

    return matchesKeyToken(event.key, keyToken)
}
