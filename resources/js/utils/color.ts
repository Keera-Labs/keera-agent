export const HEX_COLOR_PATTERN = /^#[0-9a-fA-F]{6}$/

export function parseHexRgb(hex: string): [number, number, number] | null {
    if (!HEX_COLOR_PATTERN.test(hex)) return null
    return [
        parseInt(hex.slice(1, 3), 16),
        parseInt(hex.slice(3, 5), 16),
        parseInt(hex.slice(5, 7), 16),
    ]
}

export function contrastForeground(hex: string): string {
    const rgb = parseHexRgb(hex)
    if (!rgb) return '#FFFFFF'
    const [r, g, b] = rgb
    const luminance = 0.299 * r + 0.587 * g + 0.114 * b
    return luminance > 160 ? '#2A1F00' : '#FFFFFF'
}

export function tileLetter(name: string, fallback = 'P'): string {
    return (name.trim()[0] ?? fallback).toUpperCase()
}
