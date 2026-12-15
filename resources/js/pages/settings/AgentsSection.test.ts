// @vitest-environment happy-dom
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { reactive } from 'vue'
import { findSection } from '@/pages/settings/registry'
import { useSettingsFormStore } from '@/stores/settingsFormStore'
import type { AgentTemplate } from '@/types/agent'
import type { Project } from '@/types/type'
import AgentsSection from './AgentsSection.vue'

const httpGetMock = vi.fn()
const httpPostMock = vi.fn()
const httpPatchMock = vi.fn()
const httpDeleteMock = vi.fn()

const PROJECTS: Project[] = [
    {
        id: 1,
        name: 'Salut AI',
        slug: 'salut-ai',
        path: '~/code/salut-ai',
        language: 'Python',
        workspace_id: null,
        claude_status: null,
        system_prompt: null,
        base_branch: 'main',
        color: '#0B6E63',
    },
    {
        id: 2,
        name: 'Keera Agent',
        slug: 'keera-agent',
        path: '~/code/keera-agent',
        language: 'Python',
        workspace_id: null,
        claude_status: null,
        system_prompt: null,
        base_branch: 'dev',
        color: '#F5BC00',
    },
]

const pageState = reactive({
    props: {
        projects: PROJECTS,
    },
})

vi.mock('@inertiajs/vue3', () => ({
    usePage: () => pageState,
    router: { visit: vi.fn(), reload: vi.fn() },
    useHttp: (initial: Record<string, unknown> = {}) => {
        let transformer: (() => Record<string, unknown>) | null = null
        const instance: Record<string, unknown> = {
            ...initial,
            transform(fn: () => Record<string, unknown>) {
                transformer = fn
                return instance
            },
            get: (url: string, opts?: unknown) => httpGetMock(url, opts),
            post: (url: string, opts?: unknown) => {
                const payload = transformer ? transformer() : { ...instance }
                transformer = null
                return httpPostMock(url, payload, opts)
            },
            patch: (url: string, opts?: unknown) => {
                const payload = transformer ? transformer() : { ...instance }
                transformer = null
                return httpPatchMock(url, payload, opts)
            },
            delete: (url: string, opts?: unknown) => httpDeleteMock(url, opts),
        }
        return instance
    },
}))

function makeTemplate(overrides: Partial<AgentTemplate> = {}): AgentTemplate {
    return {
        id: 1,
        name: 'Software Engineer',
        description: 'Builds features',
        agent_type: 'software_engineer',
        system_prompt: 'Implement tasks in {repo.path} for {project.name} on {base.branch} using {workflow.steps}.',
        provider: 'auto',
        complexity: 'auto',
        model: 'gpt-5.6-terra',
        flags: {},
        dangerously_skip_permissions: false,
        plan_mode: false,
        is_builtin: true,
        project_id: null,
        source_template_id: null,
        is_override: false,
        overrides: { provider: false, complexity: false, permissions: false, prompt: false },
        global_values: null,
        ...overrides,
    }
}

let wrapper: VueWrapper | undefined
let globalTemplates: AgentTemplate[]
let projectTemplates: AgentTemplate[]
let globalPermissions: { allow: string[]; deny: string[] }
let projectPermissions: { allow: string[]; deny: string[] }

beforeEach(() => {
    globalTemplates = [
        makeTemplate({
            id: 1,
            name: 'PM',
            agent_type: 'pm',
            provider: 'claude',
            complexity: 'hard',
            plan_mode: true,
            system_prompt: 'Coordinate {project.name}.',
        }),
        makeTemplate({
            id: 2,
            name: 'Software Engineer',
            agent_type: 'software_engineer',
            provider: 'auto',
            complexity: 'auto',
            system_prompt: 'Implement tasks in {repo.path} for {project.name} on {base.branch} using {workflow.steps}.',
        }),
    ]
    projectTemplates = [
        makeTemplate({
            id: 1,
            name: 'PM',
            agent_type: 'pm',
            provider: 'claude',
            complexity: 'hard',
            plan_mode: true,
            system_prompt: 'Coordinate {project.name}.',
            global_values: {
                provider: 'claude',
                complexity: 'hard',
                plan_mode: true,
                dangerously_skip_permissions: false,
                system_prompt: 'Coordinate {project.name}.',
            },
        }),
        makeTemplate({
            id: 20,
            name: 'Software Engineer',
            agent_type: 'software_engineer',
            provider: 'codex',
            complexity: 'hard',
            plan_mode: false,
            dangerously_skip_permissions: true,
            system_prompt: 'Salut AI custom prompt in {repo.path}.',
            is_builtin: false,
            project_id: 1,
            source_template_id: 2,
            is_override: true,
            overrides: { provider: true, complexity: true, permissions: true, prompt: true },
            global_values: {
                provider: 'auto',
                complexity: 'auto',
                plan_mode: false,
                dangerously_skip_permissions: false,
                system_prompt: 'Implement tasks in {repo.path} for {project.name} on {base.branch} using {workflow.steps}.',
            },
        }),
    ]
    globalPermissions = { allow: ['Bash(pytest)'], deny: ['Bash(rm -rf *)'] }
    projectPermissions = { allow: ['Bash(uv run *)'], deny: [] }

    httpGetMock.mockReset()
    httpPostMock.mockReset()
    httpPatchMock.mockReset()
    httpDeleteMock.mockReset()

    httpGetMock.mockImplementation((url: string) => {
        if (url === '/api/agent-templates') return Promise.resolve([...globalTemplates])
        if (url === '/api/projects/1/agent-templates') return Promise.resolve([...projectTemplates])
        if (url === '/api/default-permissions') return Promise.resolve({ ...globalPermissions })
        if (url === '/api/projects/1/permissions') return Promise.resolve({ ...projectPermissions })
        if (url === '/api/workflows') {
            return Promise.resolve({
                data: [
                    {
                        id: '1',
                        attributes: {
                            id: 1,
                            slug: 'full',
                            name: 'Full review',
                            description: 'Full review workflow',
                            is_builtin: true,
                            is_default: true,
                            steps: [
                                { id: 'build', name: 'Build', role: 'Software Engineer', pass_condition: 'tests pass', fail_action: null },
                                { id: 'self-review', name: 'Self-review', role: 'Same engineer', pass_condition: 'the checklist is complete', fail_action: 'back to Build' },
                                { id: 'peer-review', name: 'Peer review', role: 'Code Reviewer', pass_condition: 'the reviewer approves', fail_action: 'back to Build' },
                                { id: 'qa', name: 'QA', role: 'QA', pass_condition: 'QA signs off', fail_action: 'back to Build' },
                                { id: 'merge', name: 'Merge', role: 'You', pass_condition: 'you approve the PR', fail_action: 'ask me' },
                            ],
                        },
                    },
                ],
            })
        }
        if (url === '/api/projects/1/workflow') {
            return Promise.resolve({
                data: {
                    project_id: 1,
                    mode: 'global',
                    source: 'global',
                    is_override: false,
                    workflow_id: 1,
                    workflow_slug: 'full',
                    workflow_name: 'Full review',
                    steps: [
                        { id: 'build', name: 'Build', role: 'Software Engineer', pass_condition: 'tests pass', fail_action: null },
                        { id: 'self-review', name: 'Self-review', role: 'Same engineer', pass_condition: 'the checklist is complete', fail_action: 'back to Build' },
                        { id: 'peer-review', name: 'Peer review', role: 'Code Reviewer', pass_condition: 'the reviewer approves', fail_action: 'back to Build' },
                        { id: 'qa', name: 'QA', role: 'QA', pass_condition: 'QA signs off', fail_action: 'back to Build' },
                        { id: 'merge', name: 'Merge', role: 'You', pass_condition: 'you approve the PR', fail_action: 'ask me' },
                    ],
                },
            })
        }
        if (url === '/api/projects/2/workflow') {
            return Promise.resolve({
                data: {
                    project_id: 2,
                    mode: 'global',
                    source: 'global',
                    is_override: true,
                    workflow_id: 2,
                    workflow_slug: 'quick',
                    workflow_name: 'Quick',
                    steps: [
                        { id: 'build', name: 'Build', role: 'Software Engineer', pass_condition: 'tests pass', fail_action: null },
                        { id: 'self-review', name: 'Self-review', role: 'Same engineer', pass_condition: 'the checklist is complete', fail_action: 'back to Build' },
                        { id: 'merge', name: 'Merge', role: 'You', pass_condition: 'you approve the PR', fail_action: 'ask me' },
                    ],
                },
            })
        }
        return Promise.resolve([])
    })

    httpPatchMock.mockImplementation((url: string, payload: Record<string, unknown>) => {
        if (url === '/api/default-permissions') {
            globalPermissions = {
                allow: (payload.allow as string[]) ?? [],
                deny: (payload.deny as string[]) ?? [],
            }
            return Promise.resolve({ ...globalPermissions })
        }
        if (url === '/api/projects/1/permissions') {
            projectPermissions = {
                allow: (payload.allow as string[]) ?? [],
                deny: (payload.deny as string[]) ?? [],
            }
            return Promise.resolve({ ...projectPermissions })
        }
        const id = Number(url.split('/').pop())
        const list = url.startsWith('/api/projects/') ? projectTemplates : globalTemplates
        const existing = list.find(t => t.id === id) ?? makeTemplate({ id })
        const updated = { ...existing, ...payload }
        return Promise.resolve(updated)
    })

    httpPostMock.mockImplementation((url: string, payload: Record<string, unknown>) => {
        if (url.endsWith('/agent-templates')) {
            return Promise.resolve(makeTemplate({ id: 99, is_builtin: false, ...payload }))
        }
        return Promise.resolve({ ok: true })
    })

    httpDeleteMock.mockResolvedValue({ ok: true })
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve({ ok: true, json: () => Promise.resolve([]) })))
})

afterEach(() => {
    wrapper?.unmount()
    wrapper = undefined
    vi.unstubAllGlobals()
})

async function mountSection(scope: 'global' | 'project', project: Project | null = null) {
    const pinia = createPinia()
    const section = findSection(scope, 'agents')
    wrapper = mount(AgentsSection, {
        props: { scope, project, section },
        global: { plugins: [pinia, PiniaColada] },
    })
    await flushPromises()
    return { w: wrapper, formStore: useSettingsFormStore(pinia) }
}

describe('AgentsSection', () => {
    it('renders global personas, edits provider/complexity/permissions, shows danger banner, and saves via form store', async () => {
        const { w, formStore } = await mountSection('global')

        expect(w.find('[data-persona-id="1"]').text()).toContain('PM')
        expect(w.find('[data-persona-id="2"]').text()).toContain('Software Engineer')

        await w.get('[data-persona-id="2"]').trigger('click')
        expect(w.get('[data-testid="persona-title"]').text()).toBe('Software Engineer')

        await w.get('[data-provider-option="claude"]').trigger('click')
        await w.get('[data-complexity-option="hard"]').trigger('click')
        await w.get('[data-testid="flag-skip-permissions"]').trigger('change')

        expect(w.find('[data-testid="skip-permissions-danger-banner"]').exists()).toBe(true)
        expect(formStore.dirty).toBe(true)

        await formStore.saveAll()
        await flushPromises()

        expect(httpPatchMock).toHaveBeenCalledWith(
            '/api/agent-templates/2',
            expect.objectContaining({
                provider: 'claude',
                complexity: 'hard',
                dangerously_skip_permissions: true,
                plan_mode: false,
            }),
            expect.anything(),
        )
    })

    it('renders prompt preview with real project workflow steps, base branch, and project switcher in global scope', async () => {
        const { w } = await mountSection('global')

        await w.get('[data-persona-id="2"]').trigger('click')
        await w.get('[data-prompt-tab="preview"]').trigger('click')
        await flushPromises()

        const preview = w.get('[data-testid="prompt-preview"]')
        expect(preview.text()).toContain('~/code/salut-ai')
        expect(preview.text()).toContain('Salut AI')
        expect(preview.text()).toContain('main')
        expect(preview.text()).toContain('Build → Self-review → Peer review → QA → Merge')
        expect(w.get('[data-testid="prompt-preview-workflow-title"]').text()).toBe(
            'WORKFLOW · FULL REVIEW — ADDED AUTOMATICALLY',
        )

        await w.get('[data-preview-project="keera-agent"]').trigger('click')
        await flushPromises()

        expect(preview.text()).toContain('~/code/keera-agent')
        expect(preview.text()).toContain('Keera Agent')
        expect(preview.text()).toContain('dev')
        expect(preview.text()).toContain('Build → Self-review → Merge')
        expect(w.get('[data-testid="prompt-preview-workflow-title"]').text()).toBe(
            'WORKFLOW · QUICK — ADDED AUTOMATICALLY',
        )
        expect(w.findAll('[data-testid="prompt-preview-workflow-steps"] li')).toHaveLength(3)
    })

    it('creates a new agent template with live sidebar draft preview', async () => {
        const { w, formStore } = await mountSection('global')

        await w.get('[data-testid="new-persona-btn"]').trigger('click')
        expect(w.find('[data-testid="new-persona-draft-item"]').exists()).toBe(true)

        await w.get('[data-testid="persona-name-input"]').setValue('Code Reviewer')
        await w.get('[data-provider-option="codex"]').trigger('click')
        await w.get('[data-complexity-option="medium"]').trigger('click')

        const draftCard = w.get('[data-testid="new-persona-draft-item"]')
        expect(draftCard.text()).toContain('CR')
        expect(draftCard.text()).toContain('Code Reviewer')
        expect(draftCard.text()).toContain('Codex')
        expect(draftCard.text()).toContain('Medium')

        await formStore.saveAll()
        await flushPromises()

        expect(httpPostMock).toHaveBeenCalledWith(
            '/api/agent-templates',
            expect.objectContaining({
                name: 'Code Reviewer',
                provider: 'codex',
                complexity: 'medium',
            }),
            expect.anything(),
        )
    })

    it('shows global banner in project scope, unlocks override, displays per-field OVERRIDE badges, and resets to global', async () => {
        const { w } = await mountSection('project', PROJECTS[0])

        expect(w.find('[data-testid="use-global-prompt-banner"]').exists()).toBe(true)
        expect(w.get('[data-testid="use-global-prompt-banner"]').text()).toContain('This project uses the global PM prompt.')
        expect(w.get('[data-testid="persona-prompt-textarea"]').attributes('readonly')).toBeDefined()

        await w.get('[data-testid="override-for-project-btn"]').trigger('click')
        expect(w.find('[data-testid="use-global-prompt-banner"]').exists()).toBe(false)
        expect(w.get('[data-testid="persona-prompt-textarea"]').attributes('readonly')).toBeUndefined()

        await w.get('[data-persona-id="20"]').trigger('click')
        expect(w.find('[data-testid="override-badge-provider"]').exists()).toBe(true)
        expect(w.find('[data-testid="override-badge-complexity"]').exists()).toBe(true)
        expect(w.find('[data-testid="override-badge-permissions"]').exists()).toBe(true)
        expect(w.find('[data-testid="override-badge-prompt"]').exists()).toBe(true)

        await w.get('[data-testid="reset-to-global-btn"]').trigger('click')
        await flushPromises()
        expect(httpDeleteMock).toHaveBeenCalledWith('/api/projects/1/agent-templates/20', expect.anything())
    })

    it('preserves global and project allow/deny default permissions in the subsection', async () => {
        const { w, formStore } = await mountSection('project', PROJECTS[0])

        await w.get('[data-testid="default-permissions-nav"]').trigger('click')
        expect(w.find('[data-testid="default-permissions-subsection"]').exists()).toBe(true)
        expect(w.text()).toContain('Bash(uv run *)')

        const inputs = w.findAll('[data-testid="default-permissions-subsection"] input')
        await inputs[0].setValue('Bash(pytest)')
        await inputs[0].trigger('keydown', { key: 'Enter' })
        expect(formStore.dirty).toBe(true)

        await formStore.saveAll()
        await flushPromises()

        expect(httpPatchMock).toHaveBeenCalledWith(
            '/api/projects/1/permissions',
            expect.objectContaining({
                allow: ['Bash(uv run *)', 'Bash(pytest)'],
                deny: [],
            }),
            expect.anything(),
        )
    })

    it('ignores trailing newline differences when computing prompt override and dirty state', async () => {
        projectTemplates = [
            makeTemplate({
                id: 30,
                name: 'PM',
                agent_type: 'pm',
                provider: 'codex',
                complexity: 'hard',
                plan_mode: true,
                system_prompt: 'Coordinate {project.name}.',
                is_builtin: false,
                project_id: 1,
                source_template_id: 1,
                is_override: true,
                overrides: { provider: true, complexity: false, permissions: false, prompt: false },
                global_values: {
                    provider: 'claude',
                    complexity: 'hard',
                    plan_mode: true,
                    dangerously_skip_permissions: false,
                    system_prompt: 'Coordinate {project.name}.\n',
                },
            }),
        ]

        const { w, formStore } = await mountSection('project', PROJECTS[0])

        expect(w.find('[data-testid="override-badge-provider"]').exists()).toBe(true)
        expect(w.find('[data-testid="override-badge-prompt"]').exists()).toBe(false)
        expect(w.find('[data-testid="use-global-prompt-banner"]').exists()).toBe(true)
        expect(w.get('[data-testid="persona-prompt-textarea"]').attributes('readonly')).toBeDefined()
        expect(formStore.dirty).toBe(false)
    })
})
