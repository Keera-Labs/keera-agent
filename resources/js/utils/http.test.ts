import { useHttp } from '@inertiajs/vue3'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { mockHttp } from '@/utils/mockHttp'
import {
    ValidationError,
    errorMessage,
    failedBody,
    failedFields,
    failedStatus,
    failWith,
    ignoreFailedResponse,
    throwValidationError,
} from '@/utils/http'

const reply = (status: number, body: unknown) => ({ status, ok: status < 300, json: () => body })

function failedRequest(status: number, body: unknown, onError = throwValidationError) {
    mockHttp(() => reply(status, body))
    return useHttp({ name: 'x' }).post('/api/things', { onError }).then(
        () => { throw new Error('expected the request to fail') },
        (error: unknown) => error,
    )
}

afterEach(() => vi.unstubAllGlobals())

describe('validation errors', () => {
    it('passes a 422 errors bag to onError', async () => {
        const error = await failedRequest(422, { message: 'Invalid', errors: { name: ['Name is required'] } })

        expect(error).toBeInstanceOf(ValidationError)
        expect((error as ValidationError).errors).toEqual({ name: 'Name is required' })
        expect(errorMessage(error, 'fallback')).toBe('Name is required')
        expect(failedStatus(error)).toBe(422)
    })

    it('turns a hand-written { error } 422 body into an errors bag', async () => {
        const error = await failedRequest(422, { error: 'Path already taken' })

        expect(errorMessage(error, 'fallback')).toBe('Path already taken')
        expect(failedFields(error)).toEqual({ error: 'Path already taken' })
    })

    it('keeps extra string fields of a hand-written 422 body', async () => {
        const error = await failedRequest(422, { error: 'path_not_found', expanded: '/home/me/app' })

        expect(failedFields(error)).toEqual({ error: 'path_not_found', expanded: '/home/me/app' })
    })

    it('strips the pydantic "Value error, " prefix from the message', () => {
        expect(new ValidationError({ answer: ['Value error, Pick an option'] }).message).toBe('Pick an option')
    })
})

describe('failed responses', () => {
    it('reads error or detail from a non-422 body', async () => {
        expect(errorMessage(await failedRequest(500, { error: 'Boom' }), 'fallback')).toBe('Boom')
        expect(errorMessage(await failedRequest(404, { detail: 'Missing' }), 'fallback')).toBe('Missing')
        expect(errorMessage(await failedRequest(500, null), 'fallback')).toBe('fallback')
    })

    it('exposes the status and parsed body', async () => {
        const error = await failedRequest(409, { error: 'Conflict', etag: 'abc' })

        expect(failedStatus(error)).toBe(409)
        expect(failedBody(error)).toEqual({ error: 'Conflict', etag: 'abc' })
    })

    it('ignores failed responses but rethrows anything else', async () => {
        expect(ignoreFailedResponse(await failedRequest(500, {}))).toBeNull()
        expect(() => ignoreFailedResponse(new TypeError('offline'))).toThrow('offline')
    })

    it('uses the network message when no response came back', () => {
        const offline = new TypeError('Failed to fetch')

        expect(failedStatus(offline)).toBeNull()
        expect(errorMessage(offline, 'fallback', 'Network error')).toBe('Network error')
    })

    it('failWith replaces the error and keeps the original as cause', () => {
        const original = new Error('raw')

        expect(() => failWith('Failed to load')(original)).toThrow(expect.objectContaining({ message: 'Failed to load', cause: original }))
    })
})
