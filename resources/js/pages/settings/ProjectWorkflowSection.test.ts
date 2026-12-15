// @vitest-environment happy-dom
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { findSection } from '@/pages/settings/registry'
import { useSettingsFormStore } from '@/stores/settingsFormStore'
import type { Project } from '@/types/type'
import ProjectWorkflowSection from './ProjectWorkflowSection.vue'

const httpGetMock = vi.fn()
const httpPutMock = vi.fn()
const httpDeleteMock = vi.fn()

vi.mock('@inertiajs/vue3', () => ({
    useHttp: (initial: Record<string, unknown> = {}) => {
        const instance: Record<string, unknown> = {
            ...initial,
            get: (url: string) => httpGetMock(url),
            put: (url: string) => httpPutMock(url, { ...initial }),
            delete: (url: string) => httpDeleteMock(url),
        }
        return instance
    },
}))

const project: Project = {
    id: 7,
    name: 'Keera Agent',
    slug: 'keera-agent',
    path: '/tmp/keera',
    language: 'Python',
    workspace_id: null,
    claude_status: 'idle',
    system_prompt: null,
}

const workflowsPayload = [
    {
        id: 1,
        attributes: {
            slug: 'full',
            name: 'Full review',
            description: 'Full flow',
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
            description: 'Quick flow',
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
        wrapper: mount(ProjectWorkflowSection, {
            props: {
                scope: 'project',
                project,
                section: findSection('project', 'workflow'),
            },
            global: {
                plugins: [pinia, PiniaColada],
            },
        }),
    }
}

describe('ProjectWorkflowSection', () => {
    beforeEach(() => {
        vi.clearAllMocks()
        httpGetMock.mockImplementation((url: string) => {
            if (url === '/api/workflows') {
                return Promise.resolve({ data: workflowsPayload })
            }
            if (url === '/api/projects/7/workflow') {
                return Promise.resolve({
                    data: {
                        project_id: 7,
                        mode: 'global',
                        source: 'global',
                        is_override: false,
                        workflow_id: 1,
                        workflow_slug: 'full',
                        workflow_name: 'Full review',
                        steps: workflowsPayload[0].attributes.steps,
                    },
                })
            }
            if (url === '/api/projects/7/task-rules') {
                return Promise.resolve({
                    data: {
                        task_rules: 'warn',
                        ownership_enforceable: true,
                    },
                })
            }
            return Promise.resolve({ data: null })
        })
    })

    it('switches to custom mode, adds a step, updates task rules, and saves via settingsFormStore', async () => {
        httpPutMock.mockImplementation((url: string, body: Record<string, unknown>) => {
            if (url === '/api/projects/7/workflow') {
                return Promise.resolve({
                    data: {
                        project_id: 7,
                        mode: body.mode,
                        source: body.mode,
                        is_override: true,
                        workflow_id: body.workflow_id,
                        workflow_slug: 'full',
                        workflow_name: 'Full review',
                        steps: body.custom_steps,
                    },
                })
            }
            if (url === '/api/projects/7/task-rules') {
                return Promise.resolve({
                    data: {
                        task_rules: body.task_rules,
                        ownership_enforceable: true,
                    },
                })
            }
            return Promise.resolve({ data: null })
        })

        const { wrapper } = mountSection()
        await flushPromises()

        const formStore = useSettingsFormStore()
        expect(formStore.dirty).toBe(false)

        await wrapper.find('[data-testid="workflow-source-custom"]').trigger('click')
        expect(wrapper.find('[data-testid="project-workflow-custom-notice"]').exists()).toBe(true)

        await wrapper.find('[data-testid="project-workflow-add-qa"]').trigger('click')
        await wrapper.find('[data-testid="task-rules-enforce"]').trigger('click')

        expect(formStore.dirty).toBe(true)

        await formStore.saveAll()
        await flushPromises()

        expect(httpPutMock).toHaveBeenCalledWith(
            '/api/projects/7/workflow',
            expect.objectContaining({
                mode: 'custom',
                custom_steps: expect.arrayContaining([expect.objectContaining({ name: 'QA' })]),
            }),
        )
        expect(httpPutMock).toHaveBeenCalledWith('/api/projects/7/task-rules', {
            task_rules: 'enforce',
        })
    })

    it('resets project workflow to global via DELETE /api/projects/{id}/workflow', async () => {
        httpDeleteMock.mockResolvedValue(undefined)

        const { wrapper } = mountSection()
        await flushPromises()

        await wrapper.find('[data-testid="workflow-source-custom"]').trigger('click')
        await wrapper.find('[data-testid="project-workflow-reset-button"]').trigger('click')
        await flushPromises()

        expect(httpDeleteMock).toHaveBeenCalledWith('/api/projects/7/workflow')
        expect(wrapper.find('[data-testid="workflow-source-global"]').attributes('aria-checked')).toBe(
            'true',
        )
    })
})
