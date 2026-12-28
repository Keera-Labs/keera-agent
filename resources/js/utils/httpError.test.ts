import { describe, expect, it } from 'vitest'
import {
    extractHttpError,
    extractServerError,
    extractValidationMessage,
    toHttpError,
} from './httpError'

function makeAxiosLikeError(
    message: string,
    extras: Record<string, unknown> = {},
): Error & Record<string, unknown> {
    const err = new Error(message) as Error & Record<string, unknown>
    err.name = 'AxiosError'
    err.code = 'ERR_NETWORK'
    Object.assign(err, extras)
    return err
}

describe('extractServerError', () => {
    it('returns null for nullish and primitive values', () => {
        expect(extractServerError(null)).toBeNull()
        expect(extractServerError(undefined)).toBeNull()
        expect(extractServerError('boom')).toBeNull()
        expect(extractServerError(500)).toBeNull()
    })

    it('returns null for Error and AxiosError instances with enumerable code/name and no server payload', () => {
        const networkError = makeAxiosLikeError('Network Error')
        expect(extractServerError(networkError)).toBeNull()

        const emptyResponseError = makeAxiosLikeError('Request failed with status 502', {
            response: { status: 502, data: '' },
        })
        expect(extractServerError(emptyResponseError)).toBeNull()

        const nonJsonResponseError = makeAxiosLikeError('Request failed with status 502', {
            response: { status: 502, data: '<html>Bad Gateway</html>' },
        })
        expect(extractServerError(nonJsonResponseError)).toBeNull()
    })

    it('returns null for plain response wrappers with empty or non-JSON data', () => {
        expect(
            extractServerError({
                code: 'ERR_BAD_RESPONSE',
                statusText: 'Internal Server Error',
                response: { data: '' },
            }),
        ).toBeNull()

        expect(
            extractServerError({
                code: 'ERR_BAD_RESPONSE',
                response: { data: 'plain text failure' },
            }),
        ).toBeNull()
    })

    it('extracts error from JSON-string and object response.data', () => {
        const fromJsonString = makeAxiosLikeError('Request failed with status 409', {
            response: { data: JSON.stringify({ error: 'Conflict detected.' }) },
        })
        expect(extractServerError(fromJsonString)).toBe('Conflict detected.')

        const fromObject = makeAxiosLikeError('Request failed with status 422', {
            response: { data: { error: 'Invalid configuration.' } },
        })
        expect(extractServerError(fromObject)).toBe('Invalid configuration.')
    })

    it('extracts FastAPI detail strings and detail arrays', () => {
        expect(extractServerError({ detail: 'Not allowed.' })).toBe('Not allowed.')
        expect(
            extractServerError({
                response: {
                    data: {
                        detail: [{ loc: ['body', 'name'], msg: 'Field required' }],
                    },
                },
            }),
        ).toBe('Field required')
    })

    it('extracts nested errors maps and flat field-error maps', () => {
        expect(
            extractServerError({
                errors: {
                    shell: ['Unsupported shell'],
                },
            }),
        ).toBe('Unsupported shell')

        expect(
            extractServerError({
                name: 'Name is required',
                command: 'Command is required',
            }),
        ).toBe('Name is required')
    })
})

describe('extractHttpError', () => {
    it('prefers server payload over Error.message and falls back to Error.message then fallback', () => {
        const withPayload = makeAxiosLikeError('Request failed with status 409', {
            response: { data: { error: 'Already exists.' } },
        })
        expect(extractHttpError(withPayload, 'Save failed')).toBe('Already exists.')

        const networkError = makeAxiosLikeError('Network Error')
        expect(extractHttpError(networkError, 'Save failed')).toBe('Network Error')

        const blankError = makeAxiosLikeError('')
        expect(extractHttpError(blankError, 'Save failed')).toBe('Save failed')

        expect(extractHttpError({ response: { data: '' }, code: 'ERR_BAD_RESPONSE' }, 'Save failed')).toBe(
            'Save failed',
        )
    })
})

describe('toHttpError', () => {
    it('returns an Error instance with the extracted message or fallback', () => {
        const err = toHttpError({ name: 'Duplicate name' }, 'Fallback')
        expect(err).toBeInstanceOf(Error)
        expect(err.message).toBe('Duplicate name')

        const fallbackErr = toHttpError({}, 'Fallback')
        expect(fallbackErr).toBeInstanceOf(Error)
        expect(fallbackErr.message).toBe('Fallback')
    })
})

describe('extractValidationMessage', () => {
    it('extracts the first validation error and strips the Pydantic Value error prefix', () => {
        expect(
            extractValidationMessage({
                errors: { path: ['Value error, Path must be relative'] },
            }),
        ).toBe('Path must be relative')

        expect(
            extractValidationMessage({
                errors: { name: 'Already taken' },
            }),
        ).toBe('Already taken')

        expect(extractValidationMessage({ error: 'Not a validation bag' })).toBeNull()
        expect(extractValidationMessage(null)).toBeNull()
    })
})
