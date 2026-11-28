// @vitest-environment happy-dom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { reactive } from 'vue'
import { router } from '@inertiajs/vue3'
import { agentResource, fakeSession, installPinia, project, stubFetch } from '@/pages/agents/testing'
import { useAppLayoutStore } from '@/stores/appLayoutStore'
import { useDiffStore } from '@/stores/diffStore'
import { useEditorStore } from '@/stores/editorStore'
import { useProjectStore } from '@/stores/projectStore'
import { mockedHttp } from '@/utils/mockHttp'
import AppHeader from './AppHeader.vue'
import StatusBar from './StatusBar.vue'

const page = reactive<{ component: string; props: Record<string, unknown> }>({ component: 'agents/Detail', props: {} })

vi.mock('@inertiajs/vue3', async importOriginal => ({
    ...await importOriginal<typeof import('@inertiajs/vue3')>(),
    usePage: () => page,
    router: { visit: vi.fn(), on: vi.fn(() => () => {}) },
}))

const PM = 10
const ENGINEER = 11
const REVIEWER = 12

let wrapper: VueWrapper | undefined
let store: ReturnType<typeof useAppLayoutStore>

async function mountHeader() {
    const plugins = installPinia()
    wrapper = mount({ components: { AppHeader, StatusBar }, template: '<AppHeader /><StatusBar />' }, {
        attachTo: document.body,
        global: { plugins: [...plugins] },
    })
    store = useAppLayoutStore()
    useProjectStore().setActiveProject(project)
    await flushPromises()
    return wrapper
}

function openSession(agentId: number) {
    store.agentSessions.set(agentId, fakeSession())
    store.liveSessionCount = store.sessions.size + store.agentSessions.size
}

function openFileTabs(...paths: string[]) {
    const editor = useEditorStore()
    editor.tabsByProject[project.id] = paths.map(path => ({
        projectId: project.id, path, name: path, etag: 'e', dirty: false, saving: false, conflict: false, error: null,
    }))
    return editor
}

function layoutTabStrip(tabLefts: Record<string, number>) {
    vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
        if (this.getAttribute('role') === 'tablist') return new DOMRect(0, 0, 300, 48)
        const left = tabLefts[this.textContent?.trim() ?? ''] ?? 0
        return new DOMRect(left - (this.closest('[role="tablist"]')?.scrollLeft ?? 0), 8, 100, 32)
    })
}

const tabNames = (w: VueWrapper) => w.findAll('[data-testid="session-tab"]').map(el => el.text())

const dialog = () => document.querySelector<HTMLElement>('[data-testid="confirm-delete-agent"]')

async function clickDialog(testid: string) {
    document.querySelector<HTMLElement>(`[data-testid="${testid}"]`)!.click()
    await flushPromises()
}

async function clickClose(w: VueWrapper, agentName: string) {
    const tab = w.findAll('[data-testid="session-tab"]').find(t => t.text() === agentName)!
    await tab.get('[data-testid="session-tab-close"]').trigger('click')
    await flushPromises()
}

beforeEach(() => {
    page.component = 'agents/Detail'
    localStorage.clear()
    stubFetch({
        [`/api/projects/${project.id}/agents`]: {
            data: [agentResource(ENGINEER, 'Frontend Engineer with a very long name'), agentResource(PM, 'PM', 'pm'), agentResource(REVIEWER, 'Reviewer', 'reviewer'), agentResource(13, 'Second PM', 'pm')],
        },
    })
})

afterEach(() => {
    store.sessions.clear()
    store.agentSessions.clear()
    wrapper?.unmount()
    wrapper = undefined
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
    vi.mocked(router.visit).mockClear()
})

describe('SessionTabs', () => {
    it('pins a single PM tab first and adds a tab for each agent with an open terminal', async () => {
        const w = await mountHeader()
        expect(tabNames(w)).toEqual(['PM'])

        openSession(ENGINEER)
        await flushPromises()

        expect(tabNames(w)).toEqual(['PM', 'Frontend Engineer with a very long name'])
        const dots = w.findAll('[data-testid="session-tab-dot"]').map(el => el.attributes('data-state'))
        expect(dots).toEqual(['off', 'live'])
    })

    it('marks the selected agent tab active and navigates to an agent on click', async () => {
        const w = await mountHeader()
        openSession(ENGINEER)
        store.setActiveAgentId(PM)
        await flushPromises()

        const [pmTab, engineerTab] = w.findAll('[role="tab"]')
        expect(pmTab.attributes('aria-selected')).toBe('true')
        expect(engineerTab.attributes('aria-selected')).toBe('false')

        await engineerTab.trigger('click')
        expect(store.activeAgentId).toBe(ENGINEER)
        expect(router.visit).toHaveBeenCalledWith(`/${project.slug}/agents/${ENGINEER}`)
    })

    it('shows no active tab outside the terminal pages', async () => {
        const w = await mountHeader()
        store.setActiveAgentId(PM)
        page.component = 'Tasks'
        await flushPromises()

        expect(w.get('[role="tab"]').attributes('aria-selected')).toBe('false')
    })

    it('"Just close tab" closes the terminal but keeps the agent', async () => {
        const w = await mountHeader()
        openSession(ENGINEER)
        const session = store.agentSessions.get(ENGINEER)!
        store.setActiveAgentId(ENGINEER)
        await flushPromises()

        await clickClose(w, 'Frontend Engineer with a very long name')
        await clickDialog('confirm-delete-agent-close-only')

        expect(dialog()).toBeNull()
        expect(mockedHttp()).not.toHaveBeenCalledWith(`/api/agents/${ENGINEER}`, expect.anything())
        expect(session.ws.close).toHaveBeenCalled()
        expect(store.agentSessions.has(ENGINEER)).toBe(false)
        expect(store.activeAgentId).toBeNull()
        expect(router.visit).not.toHaveBeenCalled()
        expect(tabNames(w)).toEqual(['PM'])
    })

    it('asks before deleting an agent on tab close; Cancel and Escape keep the agent and its tab', async () => {
        const w = await mountHeader()
        openSession(ENGINEER)
        store.setActiveAgentId(ENGINEER)
        await flushPromises()

        await clickClose(w, 'Frontend Engineer with a very long name')
        expect(dialog()?.textContent).toContain('Delete agent Frontend Engineer with a very long name?')
        // Enter lands on Cancel, never on Delete.
        expect(document.activeElement?.getAttribute('data-testid')).toBe('confirm-delete-agent-cancel')

        await clickDialog('confirm-delete-agent-cancel')
        expect(dialog()).toBeNull()

        await clickClose(w, 'Frontend Engineer with a very long name')
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
        await flushPromises()
        expect(dialog()).toBeNull()

        expect(mockedHttp()).not.toHaveBeenCalledWith(`/api/agents/${ENGINEER}`, expect.anything())
        expect(store.agentSessions.has(ENGINEER)).toBe(true)
        expect(tabNames(w)).toEqual(['PM', 'Frontend Engineer with a very long name'])
    })

    it('Delete removes the agent, closes its tab and moves to the neighbouring tab', async () => {
        const w = await mountHeader()
        openSession(ENGINEER)
        openSession(REVIEWER)
        const session = store.agentSessions.get(ENGINEER)!
        store.setActiveAgentId(ENGINEER)
        await flushPromises()

        await clickClose(w, 'Frontend Engineer with a very long name')
        await clickDialog('confirm-delete-agent-confirm')

        expect(mockedHttp()).toHaveBeenCalledWith(`/api/agents/${ENGINEER}`, expect.objectContaining({ method: 'DELETE' }))
        expect(dialog()).toBeNull()
        expect(session.ws.close).toHaveBeenCalled()
        expect(store.agentSessions.has(ENGINEER)).toBe(false)
        expect(tabNames(w)).toEqual(['PM', 'Reviewer'])
        expect(store.activeAgentId).toBe(REVIEWER)
        expect(router.visit).toHaveBeenCalledWith(`/${project.slug}/agents/${REVIEWER}`)
    })

    it('the PM tab can be deleted too, warning about the agents it orchestrates', async () => {
        const orchestrated = (id: number, name: string) => {
            const resource = agentResource(id, name)
            return { ...resource, attributes: { ...resource.attributes, orchestrator_id: PM } }
        }
        stubFetch({
            [`/api/projects/${project.id}/agents`]: {
                data: [agentResource(PM, 'PM', 'pm'), orchestrated(ENGINEER, 'Engineer'), orchestrated(REVIEWER, 'Reviewer'), agentResource(13, 'Second PM', 'pm')],
            },
        })
        const w = await mountHeader()
        const pmSession = fakeSession()
        store.sessions.set(project.id, pmSession)
        store.setActiveAgentId(PM)
        await flushPromises()

        await clickClose(w, 'PM')
        expect(dialog()?.textContent).toContain('Delete agent PM?')
        expect(dialog()?.textContent).toContain('This PM orchestrates 2 agents')
        // The PM tab is pinned, so there is no tab to merely close.
        expect(document.querySelector('[data-testid="confirm-delete-agent-close-only"]')).toBeNull()

        await clickDialog('confirm-delete-agent-confirm')

        expect(mockedHttp()).toHaveBeenCalledWith(`/api/agents/${PM}`, expect.objectContaining({ method: 'DELETE' }))
        expect(mockedHttp()).not.toHaveBeenCalledWith(`/api/agents/${ENGINEER}`, expect.anything())
        expect(dialog()).toBeNull()
        expect(pmSession.ws.close).toHaveBeenCalled()
        expect(store.sessions.has(project.id)).toBe(false)
        expect(tabNames(w)).toEqual(['Second PM'])
    })

    it('deleting an inactive agent tab leaves the current page alone', async () => {
        const w = await mountHeader()
        openSession(ENGINEER)
        store.setActiveAgentId(PM)
        await flushPromises()

        await clickClose(w, 'Frontend Engineer with a very long name')
        await clickDialog('confirm-delete-agent-confirm')

        expect(mockedHttp()).toHaveBeenCalledWith(`/api/agents/${ENGINEER}`, expect.objectContaining({ method: 'DELETE' }))
        expect(tabNames(w)).toEqual(['PM'])
        expect(store.activeAgentId).toBe(PM)
        expect(router.visit).not.toHaveBeenCalled()
    })

    it('shows open files as tabs beside the terminals, with a dirty marker', async () => {
        const w = await mountHeader()
        store.setActiveAgentId(PM)
        const editor = useEditorStore()
        editor.tabsByProject[project.id] = [
            { projectId: project.id, path: 'src/app.ts', name: 'app.ts', etag: 'e1', dirty: true, saving: false, conflict: false, error: null },
            { projectId: project.id, path: 'README.md', name: 'README.md', etag: 'e2', dirty: false, saving: false, conflict: false, error: null },
        ]
        editor.activate(project.id, 'src/app.ts')
        await flushPromises()

        const fileTabs = w.findAll('[data-testid="editor-tab"]')
        expect(fileTabs.map(t => t.text())).toEqual(['app.ts', 'README.md'])
        expect(fileTabs.map(t => t.attributes('data-dirty'))).toEqual(['true', 'false'])
        expect(fileTabs.map(t => t.attributes('data-save-status'))).toEqual(['unsaved', 'saved'])
        expect(fileTabs.map(t => t.get('[data-testid="editor-tab-dot"]').classes())).toEqual([
            expect.arrayContaining(['rounded-full', 'bg-amber-500']),
            expect.arrayContaining(['rounded-full', 'bg-sky-500']),
        ])
        const selected = w.findAll('[role="tab"][aria-selected="true"]')
        expect(selected.map(t => t.text())).toEqual(['app.ts'])

        await fileTabs[1].trigger('click')
        expect(editor.activeTab?.path).toBe('README.md')

        const close = vi.spyOn(editor, 'close').mockResolvedValue(true)
        await fileTabs[0].get('[data-testid="editor-tab-close"]').trigger('click')
        expect(close).toHaveBeenCalledWith(project.id, 'src/app.ts')
    })

    it('scrolls the tab strip just enough to show the active file tab', async () => {
        layoutTabStrip({ 'a.ts': 100, 'b.ts': 500 })
        const w = await mountHeader()
        const strip = w.get('[role="tablist"]').element
        const editor = openFileTabs('a.ts', 'b.ts')

        editor.activate(project.id, 'b.ts')
        await flushPromises()
        expect(strip.scrollLeft).toBe(300)

        editor.activate(project.id, 'a.ts')
        await flushPromises()
        expect(strip.scrollLeft).toBe(100)
    })

    it('shows a file tab that is already active on first render', async () => {
        layoutTabStrip({ 'a.ts': 100, 'b.ts': 500 })
        const plugins = installPinia()
        store = useAppLayoutStore()
        useProjectStore().setActiveProject(project)
        openFileTabs('a.ts', 'b.ts').activate(project.id, 'b.ts')

        wrapper = mount(AppHeader, { attachTo: document.body, global: { plugins: [...plugins] } })

        expect(wrapper.get('[role="tablist"]').element.scrollLeft).toBe(300)
    })

    it('labels committed diff tabs apart from index and working tree diffs of the same file', async () => {
        const w = await mountHeader()
        const diffs = useDiffStore()
        const target = { projectId: project.id, worktree: null }
        diffs.open(target, 'src/app.ts', false, { committed: true, base: 'dev' })
        diffs.open(target, 'src/app.ts', false)
        diffs.open(target, 'src/app.ts', true)
        await flushPromises()

        const tabs = w.findAll('[data-testid="diff-tab"]')
        expect(tabs.map(t => t.text())).toEqual(['app.ts (Committed vs dev)', 'app.ts (Working Tree)', 'app.ts (Index)'])
        expect(tabs.map(t => t.attributes('title'))).toEqual([
            'src/app.ts · Committed (merge-base with dev ↔ HEAD)',
            'src/app.ts · Changes (Index ↔ Working tree)',
            'src/app.ts · Staged (HEAD ↔ Index)',
        ])
    })
})

describe('Header toolbar', () => {
    it('leaves search to the sidebar and commands to the right panel', async () => {
        const w = await mountHeader()
        expect(w.find('[data-testid="command-button"]').exists()).toBe(false)
        expect(w.find('[data-testid="run-menu-button"]').exists()).toBe(false)
    })

    it('offers a way back only for hidden panels and persists reopening them', async () => {
        const w = await mountHeader()
        expect(w.find('[data-testid="show-panel-left"]').exists()).toBe(false)

        store.sidebarOpen = false
        await flushPromises()
        await w.get('[data-testid="show-panel-left"]').trigger('click')
        await w.get('[data-testid="show-panel-right"]').trigger('click')
        await flushPromises()

        expect(store.sidebarOpen).toBe(true)
        expect(store.rightPanelOpen).toBe(true)
        expect(localStorage.getItem('keera.layout.sidebarOpen')).toBe('true')
        expect(localStorage.getItem('keera.layout.rightPanelOpen')).toBe('true')
        expect(w.find('[data-testid="show-panel-left"]').exists()).toBe(false)
        expect(w.find('[data-testid="show-panel-right"]').exists()).toBe(false)
    })

    it('restores persisted toggles on load', async () => {
        localStorage.setItem('keera.layout.sidebarOpen', 'false')
        localStorage.setItem('keera.layout.rightPanelOpen', 'true')
        localStorage.setItem('keera.layout.statusBarOpen', 'true')
        await mountHeader()

        expect(store.sidebarOpen).toBe(false)
        expect(store.rightPanelOpen).toBe(true)
        expect(store.statusBarOpen).toBe(true)
    })

    it('hides the status bar until it is turned on', async () => {
        await mountHeader()
        expect(store.statusBarOpen).toBe(false)
    })
})

describe('StatusBar', () => {
    it('counts running projects and open terminals', async () => {
        const w = await mountHeader()
        store.setClaudeStatus(1, 'running')
        store.setClaudeStatus(2, 'done')
        openSession(ENGINEER)
        openSession(REVIEWER)
        await flushPromises()

        expect(w.get('[data-testid="running-count"]').text()).toBe('1 running')
        expect(w.get('[data-testid="terminal-count"]').text()).toBe('2')
        expect(w.find('[data-testid="usage-placeholder"]').exists()).toBe(true)
    })

    it('shows today\'s token usage of the active project', async () => {
        stubFetch({
            '/api/projects/1/usage': {
                data: { attributes: {
                    today: { input: 1, output: 2, cache_creation: 3, cache_read: 45_000, total: 45_006 },
                    agents: {},
                } },
            },
        })
        const w = await mountHeader()
        await flushPromises()

        expect(w.get('[data-testid="usage-today"]').text()).toBe('Today 45K tok')
        expect(w.find('[data-testid="usage-placeholder"]').exists()).toBe(false)
    })

    it('shows the plan limit bars from the latest statusline report', async () => {
        const resetsAt = Math.floor(Date.now() / 1000) + 2 * 3600 + 5 * 60
        stubFetch({
            '/api/projects/1/usage': {
                data: { attributes: {
                    today: { input: 0, output: 0, cache_creation: 0, cache_read: 0, total: 0 },
                    agents: {},
                    reports: {},
                    limits: { five_hour: { used_percentage: 23.5, resets_at: resetsAt }, seven_day: null },
                } },
            },
        })
        const w = await mountHeader()
        await flushPromises()

        const bar = w.get('[data-testid="limit-five_hour"]')
        const clock = new Date(resetsAt * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
        expect(bar.text().replace(/\s+/g, ' ')).toBe(`Claude: 5h limit 77% left · resets at ${clock}`)
        expect(bar.attributes('title')).toBe(bar.text())
        expect(w.find('[data-testid="limit-seven_day"]').exists()).toBe(false)
    })
    it('shows Codex and other provider limits separately with remaining usage and resets', async () => {
        const reset = Math.floor(Date.now() / 1000) + 2 * 86400 + 3 * 3600
        stubFetch({
            '/api/projects/1/usage': { data: { attributes: {
                today: { input: 0, output: 0, cache_creation: 0, cache_read: 0, total: 0 }, agents: {}, reports: {}, limits: null,
                provider_limits: {
                    codex: { five_hour: { used_percentage: 70, resets_at: reset }, seven_day: { used_percentage: 67, resets_at: reset } },
                    claude: { five_hour: { used_percentage: 10, resets_at: reset }, seven_day: null },
                },
            } } },
        })
        const w = await mountHeader()
        await flushPromises()
        expect(w.get('[data-testid="limit-five_hour"][data-provider="codex"]').text()).toContain('Codex: 5h limit 30% left · resets at')
        expect(w.get('[data-testid="limit-seven_day"][data-provider="codex"]').text()).toContain('Weekly limit 33% left · resets in 2d 3h')
        expect(w.get('[data-testid="limit-five_hour"][data-provider="claude"]').text()).toContain('90% left')
    })

})
