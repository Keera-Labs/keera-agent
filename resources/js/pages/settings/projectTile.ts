import { contrastForeground, HEX_COLOR_PATTERN, tileLetter } from '@/utils/color'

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
    return contrastForeground(hex)
}

export function projectTileColors(slug: string, color?: string | null): TileColors {
    if (color && HEX_COLOR_PATTERN.test(color)) {
        return { bg: color, fg: contrastForeground(color) }
    }
    let hash = 0
    for (let i = 0; i < slug.length; i++) {
        hash = (hash * 31 + slug.charCodeAt(i)) >>> 0
    }
    const bg = PROJECT_COLORS[hash % PROJECT_COLORS.length]
    return { bg, fg: contrastForeground(bg) }
}

export function projectTileLetter(name: string): string {
    return tileLetter(name)
}
