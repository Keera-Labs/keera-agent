function firstString(value: unknown): string | null {
    if (typeof value === 'string') {
        const trimmed = value.trim()
        return trimmed || null
    }
    if (Array.isArray(value)) {
        for (const item of value) {
            if (typeof item === 'string' && item.trim()) return item.trim()
            if (item && typeof item === 'object' && 'msg' in item && typeof item.msg === 'string' && item.msg.trim()) {
                return item.msg.trim()
            }
        }
    }
    return null
}

function extractFromRecord(record: Record<string, unknown>, includeFieldValues: boolean): string | null {
    if (typeof record.error === 'string' && record.error.trim()) return record.error.trim()
    if (record.errors && typeof record.errors === 'object' && !Array.isArray(record.errors)) {
        for (const value of Object.values(record.errors as Record<string, unknown>)) {
            const msg = firstString(value)
            if (msg) return msg
        }
    }
    const detail = firstString(record.detail)
    if (detail) return detail
    if (includeFieldValues) {
        for (const value of Object.values(record)) {
            const msg = firstString(value)
            if (msg) return msg
        }
    }
    return null
}

function parseJsonRecord(raw: string): Record<string, unknown> | null {
    try {
        const parsed = JSON.parse(raw)
        if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
            return parsed as Record<string, unknown>
        }
    } catch {}
    return null
}

export function extractServerError(err: unknown): string | null {
    if (!err || typeof err !== 'object') return null

    const obj = err as Record<string, unknown>
    if (obj.response && typeof obj.response === 'object') {
        const data = (obj.response as Record<string, unknown>).data
        if (typeof data === 'string') {
            const parsed = parseJsonRecord(data)
            if (parsed) {
                const msg = extractFromRecord(parsed, true)
                if (msg) return msg
            }
        } else if (data && typeof data === 'object' && !Array.isArray(data)) {
            const msg = extractFromRecord(data as Record<string, unknown>, true)
            if (msg) return msg
        }
    }

    const allowFieldScan = !(err instanceof Error) && !('response' in obj)
    return extractFromRecord(obj, allowFieldScan)
}

export function extractHttpError(err: unknown, fallback: string): string {
    return extractServerError(err) ?? (err instanceof Error && err.message ? err.message : fallback)
}

export function toHttpError(err: unknown, fallback: string): Error {
    return new Error(extractHttpError(err, fallback))
}

export function extractValidationMessage(body: unknown): string | null {
    if (!body || typeof body !== 'object') return null
    const errors = (body as Record<string, unknown>).errors
    if (!errors || typeof errors !== 'object') return null
    for (const value of Object.values(errors as Record<string, unknown>)) {
        const msg = firstString(value)
        if (msg) return msg.replace(/^Value error,\s*/i, '')
    }
    return null
}
