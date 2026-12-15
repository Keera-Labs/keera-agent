// @vitest-environment happy-dom
import { http } from '@inertiajs/vue3'
import { PiniaColada } from '@pinia/colada'
import { mount, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent } from 'vue'
import { useWorkflowMutations } from './workflowsQuery'

const requestMock = vi.fn()
const originalClient = http.getClient()
let wrapper: VueWrapper | undefined

function jsonResponse(body: unknown, status = 200) {
    return { status, data: JSON.stringify(body), headers: {} }
}

function mountMutations() {
    let api!: ReturnType<typeof useWorkflowMutations>
    const Host = defineComponent({
        setup() {
            api = useWorkflowMutations()
            return () => null
        },
    })
    wrapper = mount(Host, {
        global: { plugins: [createPinia(), PiniaColada] },
    })
    return api
}

beforeEach(() => {
    requestMock.mockReset()
    http.setClient({ request: requestMock })
})

afterEach(() => {
    wrapper?.unmount()
    wrapper = undefined
    http.setClient(originalClient)
})

describe('useWorkflowMutations', () => {
    it('surfaces the server validation error on 422 instead of throwing TypeError', async () => {
        requestMock.mockResolvedValue(
            jsonResponse(
                {
                    error: 'Step 1 must have a pass condition.',
                    errors: { error: 'Step 1 must have a pass condition.' },
                },
                422,
            ),
        )

        const api = mountMutations()

        await expect(
            api.createWorkflow({
                name: 'Broken Workflow',
                steps: [
                    {
                        id: 'build',
                        name: 'Build',
                        role: 'Software Engineer',
                        pass_condition: '',
                        fail_action: null,
                    },
                ],
            }),
        ).rejects.toThrow('Step 1 must have a pass condition.')

        await expect(
            api.updateWorkflow(1, { name: '' }),
        ).rejects.toThrow('Step 1 must have a pass condition.')

        await expect(
            api.updateProjectWorkflow(1, { mode: 'custom', custom_steps: [] }),
        ).rejects.toThrow('Step 1 must have a pass condition.')
    })

    it('surfaces the server conflict error on 409 from HttpResponseError.response.data', async () => {
        requestMock.mockResolvedValueOnce(
            jsonResponse({ error: 'Built-in workflow slugs cannot be changed.' }, 409),
        )
        requestMock.mockResolvedValueOnce(
            jsonResponse({ error: 'Built-in workflows cannot be deleted.' }, 409),
        )

        const api = mountMutations()

        await expect(
            api.updateWorkflow(1, { slug: 'renamed-full' }),
        ).rejects.toThrow('Built-in workflow slugs cannot be changed.')

        await expect(api.deleteWorkflow(1)).rejects.toThrow('Built-in workflows cannot be deleted.')
    })
})
