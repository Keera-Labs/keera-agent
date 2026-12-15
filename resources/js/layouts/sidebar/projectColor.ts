export interface ProjectColor {
    name: string
    tint: string
    tile: string
    tileText: string
    tintStyle?: Record<string, string>
    tileStyle?: Record<string, string>
}

export const PROJECT_COLORS: readonly ProjectColor[] = [
    { name: 'blue', tint: 'bg-blue-50', tile: 'bg-blue-600', tileText: 'text-white' },
    { name: 'amber', tint: 'bg-amber-100', tile: 'bg-amber-400', tileText: 'text-amber-950' },
    { name: 'green', tint: 'bg-emerald-50', tile: 'bg-emerald-700', tileText: 'text-white' },
    { name: 'purple', tint: 'bg-violet-50', tile: 'bg-violet-600', tileText: 'text-white' },
    { name: 'pink', tint: 'bg-pink-50', tile: 'bg-pink-600', tileText: 'text-white' },
    { name: 'teal', tint: 'bg-teal-50', tile: 'bg-teal-700', tileText: 'text-white' },
]

const HEX_COLOR_PATTERN = /^#[0-9a-fA-F]{6}$/

function parseHexRgb(hex: string): [number, number, number] {
    const rgb = Number.parseInt(hex.slice(1), 16)
    return [(rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255]
}

function customTileForeground(hex: string): string {
    const [r, g, b] = parseHexRgb(hex)
    const luminance = 0.299 * r + 0.587 * g + 0.114 * b
    return luminance > 160 ? '#2A1F00' : '#FFFFFF'
}

function customTintBackground(hex: string): string {
    const [r, g, b] = parseHexRgb(hex)
    const mix = (channel: number) => Math.round(channel * 0.1 + 255 * 0.9)
    return `rgb(${mix(r)}, ${mix(g)}, ${mix(b)})`
}

export function projectColor(projectId: number, savedColor?: string | null): ProjectColor {
    if (savedColor && HEX_COLOR_PATTERN.test(savedColor)) {
        return {
            name: savedColor,
            tint: '',
            tile: '',
            tileText: '',
            tintStyle: { backgroundColor: customTintBackground(savedColor) },
            tileStyle: {
                backgroundColor: savedColor,
                color: customTileForeground(savedColor),
            },
        }
    }
    const length = PROJECT_COLORS.length
    return PROJECT_COLORS[((Math.trunc(projectId) % length) + length) % length]
}
