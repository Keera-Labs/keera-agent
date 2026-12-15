export const PROJECT_COLORS = [
    '#F5BC00',
    '#0B6E63',
    '#2F6FB0',
    '#7C3AED',
    '#C2410C',
    '#1F1F1E',
] as const

export interface TileColors {
    bg: string
    fg: string
}

export function tileForeground(hex: string): string {
    const clean = hex.replace('#', '')
    if (clean.length !== 6) return '#FFFFFF'
    const rgb = Number.parseInt(clean, 16)
    const r = (rgb >> 16) & 255
    const g = (rgb >> 8) & 255
    const b = rgb & 255
    const luminance = 0.299 * r + 0.587 * g + 0.114 * b
    return luminance > 160 ? '#2A1F00' : '#FFFFFF'
}

export function projectTileColors(slug: string, color?: string | null): TileColors {
    if (color && /^#[0-9a-fA-F]{6}$/.test(color)) {
        return { bg: color, fg: tileForeground(color) }
    }
    let hash = 0
    for (let i = 0; i < slug.length; i++) {
        hash = (hash * 31 + slug.charCodeAt(i)) >>> 0
    }
    const bg = PROJECT_COLORS[hash % PROJECT_COLORS.length]
    return { bg, fg: tileForeground(bg) }
}

export function projectTileLetter(name: string): string {
    const trimmed = name.trim()
    return trimmed ? trimmed[0].toUpperCase() : 'P'
}
