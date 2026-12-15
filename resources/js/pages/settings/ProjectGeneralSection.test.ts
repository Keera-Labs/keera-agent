// @vitest-environment happy-dom
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { reactive } from 'vue'
import { DEFAULT_GENERAL_SETTINGS } from '@/queries/generalSettingsQuery'
import { useSettingsFormStore } from '@/stores/settingsFormStore'
import type { Project } from '@/types/type'
import ProjectGeneralSection from './ProjectGeneralSection.vue'
import type { SettingsSectionDefinition } from './registry'

const httpGetMock = vi.fn()
const httpPatchMock = vi.fn()
const httpPostMock = vi.fn()
const httpPutMock = vi.fn()

const pageState = reactive({
    props: {
        workspaces: {
            data: [
                {
                    id: '10',
                    attributes: { name: 'Personal', description: null, claude_config_dir: null },
                },
                {
                    id: '11',
                    attributes: { name: 'Work', description: null, claude_config_dir: null },
                },
            ],
        },
    },
})

vi.mock('@inertiajs/vue3', () => ({
    usePage: () => pageState,
    useHttp: (initial: Record<string, unknown> = {}) => {
        const instance: Record<string, unknown> = {
            ...initial,
            get: (url: string) => httpGetMock(url),
            patch: (url: string) => httpPatchMock(url, { ...instance }),
            post: (url: string) => httpPostMock(url, { ...instance }),
            put: (url: string) => httpPutMock(url, { ...instance }),
        }
        return instance
    },
}))

const SECTION: SettingsSectionDefinition = {
    id: 'general',
    label: 'General',
    group: 'project',
    scope: 'project',
    iconPath: '',
    component: ProjectGeneralSection,
    summaryKey: 'general',
}

function makeProject(overrides: Partial<Project> = {}): Project {
    return {
        id: 7,
        name: 'Keera Agent',
        slug: 'keera-agent',
        path: '~/code/keera/keera-agent',
        language: 'Python',
        workspace_id: 10,
        claude_status: 'idle',
        system_prompt: null,
        color: '#2F6FB0',
        base_branch: null,
        worktrees_dir: '.claude/worktrees',
        worktree_copy_paths: ['.env'],
        ...overrides,
    }
}

describe('ProjectGeneralSection', () => {
    let pinia: ReturnType<typeof createPinia>

    beforeEach(() => {
        pinia = createPinia()
        setActivePinia(pinia)
        httpGetMock.mockReset()
        httpPatchMock.mockReset()
        httpPostMock.mockReset()
        httpPutMock.mockReset()

        vi.stubGlobal(
            'fetch',
            vi.fn(() =>
                Promise.resolve({
                    ok: true,
                    json: () => Promise.resolve(pageState.props.workspaces),
                }),
            ),
        )

        httpGetMock.mockImplementation((url: string) => {
            if (url === '/api/settings/general') {
                return Promise.resolve({
                    data: { ...DEFAULT_GENERAL_SETTINGS, default_base_branch: 'main' },
                })
            }
            if (url === '/api/projects/7/worktree-files') {
                return Promise.resolve({ data: { paths: ['.env'] } })
            }
            return Promise.resolve({ data: {} })
        })
    })

    afterEach(() => {
        vi.restoreAllMocks()
    })

    function mountSection(project: Project) {
        return mount(ProjectGeneralSection, {
            props: {
                scope: 'project',
                project,
                section: SECTION,
            },
            global: {
                plugins: [pinia, PiniaColada],
            },
        })
    }

    it('shows Global tag when base_branch is null and switches to Custom with Reset on edit', async () => {
        const project = makeProject({ base_branch: null })
        const wrapper = mountSection(project)
        await flushPromises()

        expect(wrapper.get('[data-testid="project-general-base-branch-tag"]').text()).toBe('Global')
        expect(
            (wrapper.get('[data-testid="project-general-base-branch"]').element as HTMLInputElement)
                .value,
        ).toBe('main')
        expect(wrapper.find('[data-testid="project-general-base-branch-reset"]').exists()).toBe(
            false,
        )

        await wrapper.get('[data-testid="project-general-base-branch"]').setValue('dev')

        expect(wrapper.get('[data-testid="project-general-base-branch-tag"]').text()).toBe('Custom')
        expect(wrapper.find('[data-testid="project-general-base-branch-reset"]').exists()).toBe(
            true,
        )

        await wrapper.get('[data-testid="project-general-base-branch-reset"]').trigger('click')

        expect(wrapper.get('[data-testid="project-general-base-branch-tag"]').text()).toBe('Global')
        expect(
            (wrapper.get('[data-testid="project-general-base-branch"]').element as HTMLInputElement)
                .value,
        ).toBe('main')
    })

    it('sends base_branch null when resetting an existing custom base_branch and saves copy paths', async () => {
        const project = makeProject({ base_branch: 'dev' })
        httpPatchMock.mockResolvedValue({
            ...project,
            name: 'Keera Core',
            base_branch: null,
            worktrees_dir: '.worktrees',
            color: '#0B6E63',
        })
        httpPutMock.mockResolvedValue({ data: { paths: ['.env', '.env.local'] } })

        const wrapper = mountSection(project)
        await flushPromises()

        expect(wrapper.get('[data-testid="project-general-base-branch-tag"]').text()).toBe('Custom')

        await wrapper.get('[data-testid="project-general-name"]').setValue('Keera Core')
        await wrapper.get('[data-testid="project-general-color-1"]').trigger('click')
        await wrapper.get('[data-testid="project-general-base-branch-reset"]').trigger('click')
        await wrapper.get('[data-testid="project-general-worktrees-dir"]').setValue('.worktrees')
        await wrapper.get('[data-testid="project-general-copy-path-input"]').setValue('.env.local')
        await wrapper.get('[data-testid="project-general-copy-path-add"]').trigger('click')

        const formStore = useSettingsFormStore()
        expect(formStore.dirty).toBe(true)

        await formStore.saveAll()
        await flushPromises()

        expect(httpPatchMock).toHaveBeenCalledWith(
            '/api/projects/7',
            expect.objectContaining({
                name: 'Keera Core',
                color: '#0B6E63',
                base_branch: null,
                worktrees_dir: '.worktrees',
            }),
        )
        expect(httpPatchMock.mock.calls[0][1]).not.toHaveProperty('path')
        expect(httpPutMock).toHaveBeenCalledWith(
            '/api/projects/7/worktree-files',
            expect.objectContaining({
                paths: ['.env', '.env.local'],
            }),
        )
    })

    it('creates a new workspace inline when New workspace is selected', async () => {
        httpPostMock.mockResolvedValue({
            data: { id: '25', attributes: { name: 'Client' } },
        })

        const wrapper = mountSection(makeProject())
        await flushPromises()

        await wrapper.get('[data-testid="project-general-workspace"]').setValue('__new')
        expect(wrapper.find('[data-testid="project-general-new-workspace"]').exists()).toBe(true)

        await wrapper
            .get('[data-testid="project-general-new-workspace-input"]')
            .setValue('Client')
        await wrapper.get('[data-testid="project-general-new-workspace-submit"]').trigger('click')
        await flushPromises()

        expect(httpPostMock).toHaveBeenCalledWith(
            '/api/workspaces',
            expect.objectContaining({ name: 'Client' }),
        )
        expect(wrapper.find('[data-testid="project-general-new-workspace"]').exists()).toBe(false)
    })

    it('includes path in PATCH payload only when path is edited', async () => {
        const project = makeProject()
        httpPatchMock.mockResolvedValue({
            ...project,
            path: '~/code/keera/keera-agent-renamed',
        })

        const wrapper = mountSection(project)
        await flushPromises()

        await wrapper
            .get('[data-testid="project-general-path"]')
            .setValue('~/code/keera/keera-agent-renamed')

        const formStore = useSettingsFormStore()
        await formStore.saveAll()
        await flushPromises()

        expect(httpPatchMock).toHaveBeenCalledWith(
            '/api/projects/7',
            expect.objectContaining({
                path: '~/code/keera/keera-agent-renamed',
            }),
        )
    })

    it('syncs fields and clears dirty state when switching from project A to project B', async () => {
        const projectA = makeProject({
            id: 7,
            name: 'Project Alpha',
            slug: 'project-alpha',
            path: '~/code/alpha',
            workspace_id: 10,
            color: '#2F6FB0',
            base_branch: 'dev',
            worktrees_dir: '.claude/worktrees',
            worktree_copy_paths: ['.env'],
        })
        const projectB = makeProject({
            id: 8,
            name: 'Project Beta',
            slug: 'project-beta',
            path: '~/code/beta',
            workspace_id: 11,
            color: '#0B6E63',
            base_branch: 'release',
            worktrees_dir: '.worktrees',
            worktree_copy_paths: ['.env.prod'],
        })

        httpGetMock.mockImplementation((url: string) => {
            if (url === '/api/settings/general') {
                return Promise.resolve({
                    data: { ...DEFAULT_GENERAL_SETTINGS, default_base_branch: 'main' },
                })
            }
            if (url === '/api/projects/7/worktree-files') {
                return Promise.resolve({ data: { paths: ['.env'] } })
            }
            if (url === '/api/projects/8/worktree-files') {
                return Promise.resolve({ data: { paths: ['.env.prod'] } })
            }
            return Promise.resolve({ data: {} })
        })

        const wrapper = mountSection(projectA)
        await flushPromises()

        const formStore = useSettingsFormStore()
        expect(formStore.dirty).toBe(false)
        expect(
            (wrapper.get('[data-testid="project-general-name"]').element as HTMLInputElement).value,
        ).toBe('Project Alpha')

        await wrapper.setProps({ project: projectB })
        await flushPromises()

        expect(formStore.dirty).toBe(false)
        expect(
            (wrapper.get('[data-testid="project-general-name"]').element as HTMLInputElement).value,
        ).toBe('Project Beta')
        expect(
            (wrapper.get('[data-testid="project-general-path"]').element as HTMLInputElement).value,
        ).toBe('~/code/beta')
        expect(
            (wrapper.get('[data-testid="project-general-base-branch"]').element as HTMLInputElement)
                .value,
        ).toBe('release')
        expect(
            (
                wrapper.get('[data-testid="project-general-worktrees-dir"]')
                    .element as HTMLInputElement
            ).value,
        ).toBe('.worktrees')
        expect(wrapper.get('[data-testid="project-general-copy-paths-list"]').text()).toContain(
            '.env.prod',
        )
        expect(wrapper.get('[data-testid="project-general-copy-paths-list"]').text()).not.toContain(
            '.env\n',
        )
    })

    it('hydrates worktree copy paths cleanly when worktreeFilesQuery resolves after mount', async () => {
        let resolveFiles!: (value: { data: { paths: string[] } }) => void
        const pendingFiles = new Promise<{ data: { paths: string[] } }>(resolve => {
            resolveFiles = resolve
        })

        httpGetMock.mockImplementation((url: string) => {
            if (url === '/api/settings/general') {
                return Promise.resolve({
                    data: { ...DEFAULT_GENERAL_SETTINGS, default_base_branch: 'main' },
                })
            }
            if (url === '/api/projects/7/worktree-files') {
                return pendingFiles
            }
            return Promise.resolve({ data: {} })
        })

        const project = makeProject({ worktree_copy_paths: undefined })
        const wrapper = mountSection(project)
        const formStore = useSettingsFormStore()
        expect(formStore.dirty).toBe(false)

        resolveFiles({ data: { paths: ['.env', '.env.local'] } })
        await flushPromises()

        expect(formStore.dirty).toBe(false)
        const listText = wrapper.get('[data-testid="project-general-copy-paths-list"]').text()
        expect(listText).toContain('.env')
        expect(listText).toContain('.env.local')
    })
})
