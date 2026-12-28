import { contrastForeground, HEX_COLOR_PATTERN, parseHexRgb } from '@/utils/color'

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

function customTileForeground(hex: string): string {
    return contrastForeground(hex)
}

function customTintBackground(hex: string): string {
    const [r, g, b] = parseHexRgb(hex) ?? [0, 0, 0]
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
