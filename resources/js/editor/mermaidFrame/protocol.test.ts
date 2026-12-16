import { describe, expect, it } from 'vitest'
import { MAX_ERROR_CHARS, MAX_SOURCE_CHARS, MAX_SVG_CHARS, parseFrameMessage, parseRenderRequest } from './protocol'

const request = { type: 'render', nonce: 'n1', id: 'keera-mermaid-1', theme: 'light', text: 'graph TD\nA --> B' }

describe('parseRenderRequest', () => {
    it('accepts a well formed request', () => {
        expect(parseRenderRequest(request)).toEqual(request)
    })

    it.each([
        ['null', null],
        ['a string', 'render'],
        ['an array', [request]],
        ['extra keys', { ...request, extra: 1 }],
        ['missing key', { type: 'render', nonce: 'n1', id: 'keera-mermaid-1', theme: 'light' }],
        ['wrong type', { ...request, type: 'other' }],
        ['empty nonce', { ...request, nonce: '' }],
        ['oversized nonce', { ...request, nonce: 'n'.repeat(200) }],
        ['non-string nonce', { ...request, nonce: 5 }],
        ['unexpected id', { ...request, id: 'x" onload="alert(1)' }],
        ['unknown theme', { ...request, theme: 'forest' }],
        ['oversized text', { ...request, text: 'a'.repeat(MAX_SOURCE_CHARS + 1) }],
        ['non-string text', { ...request, text: {} }],
        ['non-plain object', Object.create({ type: 'render' })],
    ])('rejects %s', (_label, data) => {
        expect(parseRenderRequest(data)).toBeNull()
    })
})

describe('parseFrameMessage', () => {
    it('accepts ready, success and error messages', () => {
        expect(parseFrameMessage({ type: 'ready' })).toEqual({ type: 'ready' })
        expect(parseFrameMessage({ type: 'result', nonce: 'n', ok: true, svg: '<svg/>' })).toEqual({ type: 'result', nonce: 'n', ok: true, svg: '<svg/>' })
        expect(parseFrameMessage({ type: 'result', nonce: 'n', ok: false, error: 'bad' })).toEqual({ type: 'result', nonce: 'n', ok: false, error: 'bad' })
    })

    it.each([
        ['null', null],
        ['unknown type', { type: 'other' }],
        ['ready with extras', { type: 'ready', extra: 1 }],
        ['result without nonce', { type: 'result', ok: true, svg: '<svg/>' }],
        ['result with truthy non-boolean ok', { type: 'result', nonce: 'n', ok: 'yes', svg: '<svg/>' }],
        ['success with error key', { type: 'result', nonce: 'n', ok: true, svg: '<svg/>', error: 'x' }],
        ['success with non-string svg', { type: 'result', nonce: 'n', ok: true, svg: 5 }],
        ['oversized svg', { type: 'result', nonce: 'n', ok: true, svg: 'a'.repeat(MAX_SVG_CHARS + 1) }],
        ['oversized error', { type: 'result', nonce: 'n', ok: false, error: 'a'.repeat(MAX_ERROR_CHARS + 1) }],
        ['failure with svg key', { type: 'result', nonce: 'n', ok: false, error: 'x', svg: '<svg/>' }],
    ])('rejects %s', (_label, data) => {
        expect(parseFrameMessage(data)).toBeNull()
    })
})
