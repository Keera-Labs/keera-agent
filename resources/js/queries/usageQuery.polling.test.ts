// @vitest-environment happy-dom
import { PiniaColada } from '@pinia/colada'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia, type Pinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { defineComponent } from 'vue'
import { USAGE_POLL_MS, useProjectUsage } from './usageQuery'

enableAutoUnmount(afterEach)

const fetchMock = vi.fn()
let pinia: Pinia

const UsageConsumer = defineComponent({
    setup() {
        useProjectUsage(1)
        return () => null
    },
})

const mountConsumer = () => mount(UsageConsumer, { global: { plugins: [pinia, PiniaColada] } })

async function advance(ms: number) {
    await vi.advanceTimersByTimeAsync(ms)
    await flushPromises()
}

beforeEach(() => {
    vi.useFakeTimers()
    pinia = createPinia()
    setActivePinia(pinia)
    fetchMock.mockReset().mockResolvedValue({ ok: true, json: async () => ({ data: { attributes: {} } }) })
    vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
})

it.each([0, 1_000, 20_000])('polls once per interval for consumers mounted %i ms apart', async (offset) => {
    mountConsumer()
    await advance(offset)
    mountConsumer()
    await flushPromises()
    expect(fetchMock).toHaveBeenCalledTimes(1)

    await advance(USAGE_POLL_MS * 4)

    expect(fetchMock).toHaveBeenCalledTimes(5)
})

it.each([8_000, 20_000])('keeps the poll interval when a request takes %i ms', async (latency) => {
    fetchMock.mockImplementation(() => new Promise((resolve) => {
        setTimeout(() => resolve({ ok: true, json: async () => ({ data: { attributes: {} } }) }), latency)
    }))
    mountConsumer()

    await advance(USAGE_POLL_MS * 4)

    expect(fetchMock).toHaveBeenCalledTimes(5)
})
