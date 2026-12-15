<script setup lang="ts">
import { Head, router, usePage } from '@inertiajs/vue3'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import useAllProjects from '@/queries/allProjectsQuery'
import { useSettingsSummary } from '@/queries/settingsSummaryQuery'
import { useAgentSettingsStore } from '@/stores/agentSettingsStore'
import { useAppearanceSettingsStore } from '@/stores/appearanceSettingsStore'
import { useAppLayoutStore } from '@/stores/appLayoutStore'
import { useEditorSettingsStore } from '@/stores/editorSettingsStore'
import { useRemoteControlSettingsStore } from '@/stores/remoteControlSettingsStore'
import { useSettingsFormStore } from '@/stores/settingsFormStore'
import type { Project } from '@/types/type'
import AddProjectSection from './AddProjectSection.vue'
import {
    DEFAULT_SECTION_BY_SCOPE,
    findSection,
    getGroupsForScope,
    type SettingsScope,
} from './registry'
import SettingsFooter from './SettingsFooter.vue'
import SettingsNav from './SettingsNav.vue'

type SettingsPageProps = {
    projects?: Project[]
}

const page = usePage<SettingsPageProps>()
const layout = useAppLayoutStore()
const formStore = useSettingsFormStore()
const appearanceSettings = useAppearanceSettingsStore()
const editorSettings = useEditorSettingsStore()
const agentSettings = useAgentSettingsStore()
const remoteControlSettings = useRemoteControlSettingsStore()

const allProjects = useAllProjects(true)
const { byProjectSlug } = useSettingsSummary()

const projects = computed<Project[]>(() =>
    allProjects.value.length > 0 ? allProjects.value : (page.props.projects ?? []),
)

function parseQuery(url: string) {
    const queryIndex = url.indexOf('?')
    const search = queryIndex >= 0 ? url.slice(queryIndex) : ''
    const params = new URLSearchParams(search)
    return {
        project: params.get('project'),
        section: params.get('section'),
    }
}

const initialQuery = parseQuery(page.url || window.location.search)
const projectSlug = ref<string | null>(initialQuery.project)
const sectionId = ref<string | null>(initialQuery.section)

watch(
    () => page.url,
    url => {
        if (!url.startsWith('/settings')) return
        const parsed = parseQuery(url)
        projectSlug.value = parsed.project
        sectionId.value = parsed.section
    },
)

const addingProject = computed(() => sectionId.value === 'add-project')

const selectedProject = computed<Project | null>(() => {
    if (!projectSlug.value) return null
    return projects.value.find(p => p.slug === projectSlug.value) ?? null
})

const scope = computed<SettingsScope>(() => (selectedProject.value ? 'project' : 'global'))

const groups = computed(() => getGroupsForScope(scope.value))

const activeSection = computed(() => findSection(scope.value, sectionId.value))

function buildSettingsUrl(nextProject: string | null, nextSection: string): string {
    const params = new URLSearchParams()
    if (nextProject) params.set('project', nextProject)
    params.set('section', nextSection)
    return `/settings?${params.toString()}`
}

function navigateTo(nextProject: string | null, nextSection: string) {
    projectSlug.value = nextProject
    sectionId.value = nextSection
    router.visit(buildSettingsUrl(nextProject, nextSection), {
        preserveState: true,
        preserveScroll: true,
    })
}

function selectGlobal() {
    navigateTo(null, DEFAULT_SECTION_BY_SCOPE.global)
}

function selectProject(project: Project) {
    navigateTo(project.slug, DEFAULT_SECTION_BY_SCOPE.project)
}

function selectSection(id: string) {
    navigateTo(selectedProject.value?.slug ?? null, id)
}

function openAddProject() {
    navigateTo(null, 'add-project')
}

function onProjectCreated(project: Project) {
    navigateTo(project.slug, DEFAULT_SECTION_BY_SCOPE.project)
}

function onCancelAddProject() {
    navigateTo(null, DEFAULT_SECTION_BY_SCOPE.global)
}

function exitSettings() {
    formStore.discardAll()
    const target = layout.lastNonSettingsUrl || '/'
    router.visit(target)
}

function isEditableOrDialogTarget(target: EventTarget | null): boolean {
    if (document.querySelector('[role="dialog"], [aria-modal="true"], dialog[open]')) {
        return true
    }
    if (!(target instanceof HTMLElement)) return false
    const tag = target.tagName
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target.isContentEditable) {
        return true
    }
    return Boolean(target.closest('[contenteditable=""], [contenteditable="true"], [role="dialog"], [aria-modal="true"], dialog'))
}

function onKeyDown(event: KeyboardEvent) {
    if (event.key !== 'Escape' || event.defaultPrevented) return
    if (isEditableOrDialogTarget(event.target)) return
    event.preventDefault()
    exitSettings()
}

const unregisters: (() => void)[] = []

onMounted(() => {
    window.addEventListener('keydown', onKeyDown)
    unregisters.push(
        formStore.register({
            id: 'appearance',
            dirty: () => appearanceSettings.dirty,
            saveState: () => appearanceSettings.saveState,
            error: () => appearanceSettings.error,
            save: () => appearanceSettings.save(),
            discard: () => appearanceSettings.discard(),
        }),
        formStore.register({
            id: 'editor',
            dirty: () => editorSettings.dirty,
            saveState: () => editorSettings.saveState,
            error: () => editorSettings.error,
            save: () => editorSettings.save(),
            discard: () => editorSettings.discard(),
        }),
        formStore.register({
            id: 'agents',
            dirty: () => agentSettings.dirty,
            saveState: () => agentSettings.saveState,
            error: () => agentSettings.error,
            save: () => agentSettings.save(),
            discard: () => agentSettings.discard(),
        }),
        formStore.register({
            id: 'remote-control',
            dirty: () => remoteControlSettings.dirty,
            saveState: () => remoteControlSettings.saveState,
            error: () => remoteControlSettings.error,
            save: () => remoteControlSettings.save(),
            discard: () => remoteControlSettings.discard(),
        }),
    )
})

onBeforeUnmount(() => {
    window.removeEventListener('keydown', onKeyDown)
    for (const unregister of unregisters) unregister()
})
</script>

<template>
    <Head title="Settings" />
    <div
        data-testid="settings-page"
        class="flex-1 min-w-0 min-h-0 flex flex-col bg-white text-[#1F1F1E]"
    >
        <div class="flex-1 min-h-0 flex">
            <SettingsNav
                :scope="scope"
                :groups="groups"
                :active-section-id="activeSection.id"
                :adding-project="addingProject"
                :projects="projects"
                :selected-project="selectedProject"
                :summary-by-slug="byProjectSlug"
                @select-section="selectSection"
                @select-global="selectGlobal"
                @select-project="selectProject"
                @add-project="openAddProject"
                @exit="exitSettings"
            />

            <div class="flex-1 min-w-0 min-h-0 flex flex-col overflow-hidden bg-white" :data-pane="addingProject ? 'add-project' : activeSection.id">
                <AddProjectSection
                    v-if="addingProject"
                    @created="onProjectCreated"
                    @cancel="onCancelAddProject"
                />
                <component
                    :is="activeSection.component"
                    v-else
                    :key="`${scope}-${selectedProject?.id ?? 'global'}-${activeSection.id}`"
                    :scope="scope"
                    :project="selectedProject"
                    :section="activeSection"
                />
            </div>
        </div>

        <SettingsFooter />
    </div>
</template>
