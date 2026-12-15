// @vitest-environment happy-dom
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { findSection } from '@/pages/settings/registry'
import { useSettingsFormStore } from '@/stores/settingsFormStore'
import WorkflowsSection from './WorkflowsSection.vue'

const httpGetMock = vi.fn()
const httpPostMock = vi.fn()
const httpPatchMock = vi.fn()
const httpDeleteMock = vi.fn()

vi.mock('@inertiajs/vue3', () => ({
    useHttp: (initial: Record<string, unknown> = {}) => {
        const instance: Record<string, unknown> = {
            ...initial,
            get: (url: string) => httpGetMock(url),
            post: (url: string) => httpPostMock(url, { ...initial }),
            patch: (url: string) => httpPatchMock(url, { ...initial }),
            delete: (url: string) => httpDeleteMock(url),
        }
        return instance
    },
}))

const seededWorkflows = [
    {
        id: 1,
        attributes: {
            slug: 'full',
            name: 'Full review',
            description: 'Every change is reviewed twice.',
            is_builtin: true,
            is_default: true,
            steps: [
                {
                    id: 'build',
                    name: 'Build',
                    role: 'Software Engineer',
                    pass_condition: 'tests pass',
                    fail_action: null,
                },
                {
                    id: 'merge',
                    name: 'Merge',
                    role: 'You',
                    pass_condition: 'you approve the PR',
                    fail_action: 'ask me',
                },
            ],
        },
    },
    {
        id: 2,
        attributes: {
            slug: 'quick',
            name: 'Quick',
            description: 'One self-check.',
            is_builtin: true,
            is_default: false,
            steps: [
                {
                    id: 'build',
                    name: 'Build',
                    role: 'Software Engineer',
                    pass_condition: 'tests pass',
                    fail_action: null,
                },
            ],
        },
    },
]

function mountSection() {
    const pinia = createPinia()
    return {
        pinia,
        wrapper: mount(WorkflowsSection, {
            props: {
                scope: 'global',
                project: null,
                section: findSection('global', 'workflows'),
            },
            global: {
                plugins: [pinia, PiniaColada],
            },
        }),
    }
}

describe('WorkflowsSection', () => {
    beforeEach(() => {
        vi.clearAllMocks()
        httpGetMock.mockResolvedValue({ data: seededWorkflows })
    })

    it('renders seeded workflows and allows inline editing and saving via settingsFormStore', async () => {
        const updatedFull = {
            ...seededWorkflows[0],
            attributes: {
                ...seededWorkflows[0].attributes,
                steps: [
                    {
                        ...seededWorkflows[0].attributes.steps[0],
                        pass_condition: 'unit tests pass',
                    },
                    seededWorkflows[0].attributes.steps[1],
                ],
            },
        }
        httpPatchMock.mockImplementation(() => {
            httpGetMock.mockResolvedValue({ data: [updatedFull, seededWorkflows[1]] })
            return Promise.resolve({ data: updatedFull })
        })

        const { wrapper } = mountSection()
        await flushPromises()

        expect(wrapper.find('[data-testid="workflow-list-item-full"]').text()).toContain('Full review')
        expect(wrapper.find('[data-testid="workflow-list-item-quick"]').text()).toContain('Quick')

        const formStore = useSettingsFormStore()
        expect(formStore.dirty).toBe(false)

        await wrapper.find('[data-testid="step-pass-btn-0"]').trigger('click')
        const passInput = wrapper.find('[data-testid="step-pass-input-0"]')
        await passInput.setValue('unit tests pass')
        await passInput.trigger('blur')

        expect(formStore.dirty).toBe(true)

        await formStore.saveAll()
        await flushPromises()

        expect(httpPatchMock).toHaveBeenCalledWith(
            '/api/workflows/1',
            expect.objectContaining({
                name: 'Full review',
                steps: expect.arrayContaining([
                    expect.objectContaining({ pass_condition: 'unit tests pass' }),
                ]),
            }),
        )
        expect(formStore.dirty).toBe(false)
    })

    it('creates a new workflow when clicking + and saving', async () => {
        httpPostMock.mockResolvedValue({
            data: {
                id: 9,
                attributes: {
                    slug: 'release-check',
                    name: 'Release check',
                    description: 'Release gate',
                    is_builtin: false,
                    is_default: false,
                    steps: [
                        {
                            id: 'build',
                            name: 'Build',
                            role: 'Software Engineer',
                            pass_condition: 'tests pass',
                            fail_action: null,
                        },
                    ],
                },
            },
        })

        const { wrapper } = mountSection()
        await flushPromises()

        await wrapper.find('[data-testid="new-workflow-button"]').trigger('click')
        await wrapper.find('[data-testid="workflow-name-input"]').setValue('Release check')
        await wrapper.find('[data-testid="add-workflow-step-button"]').trigger('click')

        const formStore = useSettingsFormStore()
        expect(formStore.dirty).toBe(true)

        await formStore.saveAll()
        await flushPromises()

        expect(httpPostMock).toHaveBeenCalledWith(
            '/api/workflows',
            expect.objectContaining({ name: 'Release check' }),
        )
    })
})
