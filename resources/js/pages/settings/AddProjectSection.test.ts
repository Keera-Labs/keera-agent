// @vitest-environment happy-dom
import { http } from '@inertiajs/vue3'
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import AddProjectSection from './AddProjectSection.vue'

const requestMock = vi.fn()
const originalClient = http.getClient()
let wrapper: VueWrapper | undefined

function jsonResponse(body: unknown, status = 200) {
    return { status, data: JSON.stringify(body), headers: {} }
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

describe('AddProjectSection', () => {
    it('shows the Create & add prompt on 422 path_not_found and creates when confirmed', async () => {
        requestMock.mockImplementation(async (req: { method: string; url: string; data?: string }) => {
            if (req.method === 'get' && req.url.startsWith('/api/validate-path')) {
                return jsonResponse({
                    exists: false,
                    expanded: '/Users/dev/code/new-repo',
                    is_git: false,
                    branch: null,
                    remote: null,
                })
            }
            if (req.method === 'post' && req.url === '/api/projects') {
                const payload = JSON.parse(req.data ?? '{}') as Record<string, unknown>
                if (!payload.create_dir) {
                    return jsonResponse(
                        {
                            error: 'path_not_found',
                            expanded: '/Users/dev/code/new-repo',
                            errors: {
                                error: 'path_not_found',
                                expanded: '/Users/dev/code/new-repo',
                            },
                        },
                        422,
                    )
                }
                return jsonResponse(
                    {
                        id: 42,
                        name: 'New Repo',
                        slug: 'new-repo',
                        path: '~/code/new-repo',
                        language: 'Other',
                        workspace_id: null,
                    },
                    201,
                )
            }
            return jsonResponse({})
        })

        wrapper = mount(AddProjectSection, {
            global: { plugins: [createPinia(), PiniaColada] },
        })

        await wrapper.find('[data-testid="add-project-folder"]').setValue('~/code/new-repo')
        await wrapper.find('[data-testid="add-project-name"]').setValue('New Repo')
        await wrapper.find('form').trigger('submit')
        await flushPromises()

        expect(wrapper.find('[data-testid="add-project-confirm-dir"]').exists()).toBe(true)
        expect(wrapper.find('[data-testid="add-project-confirm-dir"]').text()).toContain(
            '/Users/dev/code/new-repo',
        )
        expect(wrapper.find('[data-testid="add-project-error"]').exists()).toBe(false)

        await wrapper.find('[data-testid="add-project-confirm-create"]').trigger('click')
        await flushPromises()

        const createdEvents = wrapper.emitted('created')
        expect(createdEvents).toHaveLength(1)
        expect(createdEvents?.[0]?.[0]).toMatchObject({ id: 42, slug: 'new-repo' })
    })

    it('surfaces the server error message on 409 duplicate project name', async () => {
        requestMock.mockImplementation(async (req: { method: string; url: string }) => {
            if (req.method === 'post' && req.url === '/api/projects') {
                return jsonResponse(
                    { error: 'A project with that name already exists' },
                    409,
                )
            }
            return jsonResponse({ exists: true, expanded: '/Users/dev/code/demo', is_git: false, branch: null, remote: null })
        })

        wrapper = mount(AddProjectSection, {
            global: { plugins: [createPinia(), PiniaColada] },
        })

        await wrapper.find('[data-testid="add-project-folder"]').setValue('~/code/demo')
        await wrapper.find('[data-testid="add-project-name"]').setValue('Demo')
        await wrapper.find('form').trigger('submit')
        await flushPromises()

        expect(wrapper.find('[data-testid="add-project-confirm-dir"]').exists()).toBe(false)
        expect(wrapper.find('[data-testid="add-project-error"]').text()).toBe(
            'A project with that name already exists',
        )
    })
})
