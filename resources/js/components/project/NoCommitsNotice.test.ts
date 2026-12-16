// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { installPinia } from '@/pages/agents/testing'
import type { GitStatus } from '@/queries/gitQuery'
import { gitStatus } from '@/layouts/right-panel/source-control/testing'
import NoCommitsNotice from './NoCommitsNotice.vue'

type Reply = { body: unknown; status?: number }

let status: GitStatus
let initialCommitReply: Reply
const fetchMock = vi.fn((url: string, init?: RequestInit) => {
    const reply: Reply = init?.method === 'POST' ? initialCommitReply : { body: status }
    const code = reply.status ?? 200
    return Promise.resolve({ ok: code < 400, status: code, json: () => Promise.resolve(reply.body) })
})

const render = async () => {
    const wrapper = mount(NoCommitsNotice, { props: { projectId: 9 }, global: { plugins: [...installPinia()] } })
    await flushPromises()
    return wrapper
}

beforeEach(() => {
    vi.stubGlobal('fetch', fetchMock)
    status = gitStatus({ has_commits: false, has_history: false, head: null, branch: 'main' })
    initialCommitReply = { body: { sha: 'a', short_sha: 'a', subject: 'chore: initial commit', branch: 'main' }, status: 201 }
})

afterEach(() => {
    fetchMock.mockClear()
    vi.unstubAllGlobals()
})

describe('NoCommitsNotice', () => {
    it('explains the empty repository and the fix', async () => {
        const w = await render()

        const text = w.get('[data-testid="no-commits-notice"]').text()
        expect(text).toContain('This repository has no commits yet')
        expect(text).toContain('Make an initial commit to enable agent worktrees and diffs')
        expect(text).toContain('main')
    })

    it('says the branch, not the repository, when other branches have history', async () => {
        status = gitStatus({ has_commits: false, has_history: true, branch: 'fresh' })

        const w = await render()

        expect(w.get('[data-testid="no-commits-notice"]').text()).toContain('This branch has no commits yet')
    })

    it('is hidden for a repository with commits', async () => {
        status = gitStatus({ has_commits: true })

        const w = await render()

        expect(w.find('[data-testid="no-commits-notice"]').exists()).toBe(false)
    })

    it('is hidden when the directory is not a repository', async () => {
        status = gitStatus({ is_repo: false, has_commits: false })

        const w = await render()

        expect(w.find('[data-testid="no-commits-notice"]').exists()).toBe(false)
    })

    it('creates the initial commit only on click, then refreshes the state', async () => {
        const w = await render()
        expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)

        status = gitStatus({ has_commits: true })
        await w.get('[data-testid="create-initial-commit"]').trigger('click')
        await flushPromises()

        const post = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST')!
        expect(post[0]).toBe('/api/projects/9/git/initial-commit')
        expect(w.find('[data-testid="no-commits-notice"]').exists()).toBe(false)
    })

    it('shows the server message when the commit is rejected', async () => {
        initialCommitReply = { body: { detail: 'Git identity is not configured for this repository.' }, status: 409 }
        const w = await render()

        await w.get('[data-testid="create-initial-commit"]').trigger('click')
        await flushPromises()

        expect(w.get('[data-testid="no-commits-error"]').text()).toContain('Git identity is not configured')
        expect(w.find('[data-testid="no-commits-notice"]').exists()).toBe(true)
    })
})
