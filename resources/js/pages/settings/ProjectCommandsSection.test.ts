// @vitest-environment happy-dom
import { PiniaColada } from '@pinia/colada'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Project } from '@/types/type'
import ProjectCommandsSection from './ProjectCommandsSection.vue'

type StoredCommand = {
    id: number
    project_id: number
    label: string
    command: string
    description: string
    category: string
    shortcut: string
    kind: string
    run: null
}

const project: Project = {
    id: 7,
    name: 'Salut AI',
    slug: 'salut-ai',
    path: '~/code/salut-ai',
    language: 'Python',
    workspace_id: null,
    claude_status: 'idle',
    system_prompt: null,
}

let commands: StoredCommand[]
let fetchMock: ReturnType<typeof vi.fn>
let wrapper: VueWrapper | undefined

function toResource(item: StoredCommand) {
    const { id, ...attributes } = item
    return { type: 'commands', id: String(id), attributes }
}

function mountSection(selectedProject: Project | null = project) {
    const pinia = createPinia()
    wrapper = mount(ProjectCommandsSection, {
        props: { project: selectedProject },
        attachTo: document.body,
        global: { plugins: [pinia, PiniaColada] },
    })
    return wrapper
}

beforeEach(() => {
    commands = [
        {
            id: 1,
            project_id: 7,
            label: 'Run tests',
            command: 'uv run pytest -q',
            description: '',
            category: 'General',
            shortcut: '',
            kind: 'run',
            run: null,
        },
        {
            id: 2,
            project_id: 7,
            label: 'Reset testing DB',
            command: [
                'uv run python artisan db:drop --env=testing',
                'uv run python artisan db:migrate --env=testing',
                'uv run python artisan db:seed --env=testing',
            ].join('\n'),
            description: '',
            category: 'General',
            shortcut: '',
            kind: 'run',
            run: null,
        },
    ]

    fetchMock = vi.fn((url: string, init?: RequestInit) => {
        const method = init?.method ?? 'GET'
        if (url === '/api/projects/7/commands' && method === 'GET') {
            return Promise.resolve({
                ok: true,
                status: 200,
                json: () => Promise.resolve({ data: commands.map(toResource) }),
            })
        }
        if (url === '/api/projects/7/commands' && method === 'POST') {
            const body = JSON.parse(String(init?.body))
            const created: StoredCommand = {
                id: 99,
                project_id: 7,
                label: body.label,
                command: body.command,
                description: '',
                category: 'General',
                shortcut: '',
                kind: 'run',
                run: null,
            }
            commands = [...commands, created]
            return Promise.resolve({
                ok: true,
                status: 200,
                json: () => Promise.resolve({ data: toResource(created) }),
            })
        }
        if (url.startsWith('/api/commands/') && method === 'PATCH') {
            const id = Number(url.split('/').pop())
            const body = JSON.parse(String(init?.body))
            const existing = commands.find(item => item.id === id)!
            const updated: StoredCommand = { ...existing, ...body }
            commands = commands.map(item => (item.id === id ? updated : item))
            return Promise.resolve({
                ok: true,
                status: 200,
                json: () => Promise.resolve({ data: toResource(updated) }),
            })
        }
        if (url.startsWith('/api/commands/') && method === 'DELETE') {
            const id = Number(url.split('/').pop())
            commands = commands.filter(item => item.id !== id)
            return Promise.resolve({ ok: true, status: 204, json: () => Promise.resolve({}) })
        }
        return Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({ detail: 'Not found' }) })
    })
    vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
    wrapper?.unmount()
    wrapper = undefined
    vi.unstubAllGlobals()
})

describe('ProjectCommandsSection', () => {
    it('shows the select-project fallback when no project is active', () => {
        const w = mountSection(null)

        expect(w.find('[data-testid="project-commands-empty"]').exists()).toBe(true)
        expect(fetchMock).not.toHaveBeenCalled()
    })

    it('renders the bordered command list with first line and +N more indicator', async () => {
        const w = mountSection()
        await flushPromises()

        const rows = w.findAll('[data-testid="command-row"]')
        expect(rows).toHaveLength(2)

        expect(rows[0].text()).toContain('Run tests')
        expect(rows[0].text()).toContain('uv run pytest -q')
        expect(rows[0].find('[data-testid="command-more-lines"]').exists()).toBe(false)

        expect(rows[1].text()).toContain('Reset testing DB')
        expect(rows[1].text()).toContain('uv run python artisan db:drop --env=testing')
        expect(rows[1].find('[data-testid="command-more-lines"]').text()).toBe('+2 more')
    })

    it('shows the empty list state when a project has no commands', async () => {
        commands = []
        const w = mountSection()
        await flushPromises()

        expect(w.find('[data-testid="commands-empty"]').exists()).toBe(true)
        expect(w.find('[data-testid="add-command-button"]').exists()).toBe(true)
    })

    it('creates a multiline command via the add modal', async () => {
        const w = mountSection()
        await flushPromises()

        await w.get('[data-testid="add-command-button"]').trigger('click')
        expect(w.get('#cmd-dlg-title').text()).toBe('New command')
        expect(w.find('[data-testid="project-command-delete"]').exists()).toBe(false)
        expect(w.get('[data-testid="project-command-save"]').text()).toBe('Add command')

        await w.get('[data-testid="project-command-name"]').setValue('Full check')
        await w.get('[data-testid="project-command-script"]').setValue('npm run types:check\nnpm run test:frontend')
        await w.get('[data-testid="project-command-modal"] form').trigger('submit')
        await flushPromises()

        expect(w.find('[data-testid="project-command-modal"]').exists()).toBe(false)
        expect(fetchMock).toHaveBeenCalledWith(
            '/api/projects/7/commands',
            expect.objectContaining({
                method: 'POST',
                body: JSON.stringify({
                    label: 'Full check',
                    command: 'npm run types:check\nnpm run test:frontend',
                }),
            }),
        )

        const rows = w.findAll('[data-testid="command-row"]')
        expect(rows).toHaveLength(3)
        expect(rows[2].text()).toContain('Full check')
        expect(rows[2].text()).toContain('npm run types:check')
        expect(rows[2].find('[data-testid="command-more-lines"]').text()).toBe('+1 more')
    })

    it('validates required name and command fields before submitting', async () => {
        const w = mountSection()
        await flushPromises()

        await w.get('[data-testid="add-command-button"]').trigger('click')
        await w.get('[data-testid="project-command-modal"] form').trigger('submit')

        expect(w.find('[data-testid="project-command-name-error"]').exists()).toBe(true)
        expect(w.find('[data-testid="project-command-script-error"]').exists()).toBe(true)
        expect(fetchMock).toHaveBeenCalledTimes(1)
    })

    it('edits an existing command and updates the list', async () => {
        const w = mountSection()
        await flushPromises()

        await w.get('button[aria-label="Edit Run tests"]').trigger('click')
        expect(w.get('#cmd-dlg-title').text()).toBe('Edit command')
        expect(w.find('[data-testid="project-command-delete"]').exists()).toBe(true)
        expect(w.get('[data-testid="project-command-save"]').text()).toBe('Save')

        await w.get('[data-testid="project-command-name"]').setValue('Run backend tests')
        await w.get('[data-testid="project-command-script"]').setValue('uv run python artisan db:migrate --env=testing\nuv run pytest')
        await w.get('[data-testid="project-command-modal"] form').trigger('submit')
        await flushPromises()

        expect(w.find('[data-testid="project-command-modal"]').exists()).toBe(false)
        expect(fetchMock).toHaveBeenCalledWith(
            '/api/commands/1',
            expect.objectContaining({
                method: 'PATCH',
                body: JSON.stringify({
                    label: 'Run backend tests',
                    command: 'uv run python artisan db:migrate --env=testing\nuv run pytest',
                }),
            }),
        )
        expect(w.text()).toContain('Run backend tests')
        expect(w.text()).toContain('uv run python artisan db:migrate --env=testing')
    })

    it('deletes a command from the edit modal', async () => {
        const w = mountSection()
        await flushPromises()

        await w.get('button[aria-label="Edit Run tests"]').trigger('click')
        await w.get('[data-testid="project-command-delete"]').trigger('click')
        await flushPromises()

        expect(w.find('[data-testid="project-command-modal"]').exists()).toBe(false)
        expect(fetchMock).toHaveBeenCalledWith('/api/commands/1', expect.objectContaining({ method: 'DELETE' }))
        expect(w.findAll('[data-testid="command-row"]')).toHaveLength(1)
        expect(w.text()).not.toContain('Run tests')
    })

    it('closes the command modal on Cancel, backdrop click, and Escape', async () => {
        const w = mountSection()
        await flushPromises()

        await w.get('[data-testid="add-command-button"]').trigger('click')
        await w.get('[data-testid="project-command-cancel"]').trigger('click')
        expect(w.find('[data-testid="project-command-modal"]').exists()).toBe(false)

        await w.get('[data-testid="add-command-button"]').trigger('click')
        await w.get('[data-testid="project-command-modal-backdrop"]').trigger('click')
        expect(w.find('[data-testid="project-command-modal"]').exists()).toBe(false)

        await w.get('[data-testid="add-command-button"]').trigger('click')
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', cancelable: true }))
        await flushPromises()
        expect(w.find('[data-testid="project-command-modal"]').exists()).toBe(false)
    })

    it('surfaces server errors inside the modal when saving fails', async () => {
        fetchMock.mockImplementationOnce(() =>
            Promise.resolve({
                ok: true,
                status: 200,
                json: () => Promise.resolve({ data: commands.map(toResource) }),
            }),
        )
        fetchMock.mockImplementationOnce(() =>
            Promise.resolve({
                ok: false,
                status: 422,
                json: () => Promise.resolve({ detail: 'Invalid command script' }),
            }),
        )

        const w = mountSection()
        await flushPromises()

        await w.get('[data-testid="add-command-button"]').trigger('click')
        await w.get('[data-testid="project-command-name"]').setValue('Broken')
        await w.get('[data-testid="project-command-script"]').setValue('echo hi')
        await w.get('[data-testid="project-command-modal"] form').trigger('submit')
        await flushPromises()

        expect(w.find('[data-testid="project-command-modal"]').exists()).toBe(true)
        expect(w.get('[data-testid="project-command-error"]').text()).toBe('Invalid command script')
    })
})
