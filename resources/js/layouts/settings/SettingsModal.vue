<script setup lang="ts">
import { usePage } from '@inertiajs/vue3'
import { storeToRefs } from 'pinia'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import AddProjectSection from '@/pages/settings/AddProjectSection.vue'
import {
    DEFAULT_SECTION_BY_SCOPE,
    findSection,
    getGroupsForScope,
    type SettingsScope,
} from '@/pages/settings/registry'
import SettingsFooter from '@/pages/settings/SettingsFooter.vue'
import SettingsNav from '@/pages/settings/SettingsNav.vue'
import useAllProjects from '@/queries/allProjectsQuery'
import { useSettingsSummary } from '@/queries/settingsSummaryQuery'
import { useAgentSettingsStore } from '@/stores/agentSettingsStore'
import { useAppearanceSettingsStore } from '@/stores/appearanceSettingsStore'
import { useAppLayoutStore } from '@/stores/appLayoutStore'
import { useEditorSettingsStore } from '@/stores/editorSettingsStore'
import { useRemoteControlSettingsStore } from '@/stores/remoteControlSettingsStore'
import { useSettingsFormStore } from '@/stores/settingsFormStore'
import type { Project } from '@/types/type'

type SettingsPageProps = {
    projects?: Project[]
}

const page = usePage<SettingsPageProps>()
const layout = useAppLayoutStore()
const { settingsSection, settingsProjectSlug } = storeToRefs(layout)
const formStore = useSettingsFormStore()
const appearanceSettings = useAppearanceSettingsStore()
const editorSettings = useEditorSettingsStore()
const agentSettings = useAgentSettingsStore()
const remoteControlSettings = useRemoteControlSettingsStore()

const dialogEl = ref<HTMLElement | null>(null)
const confirmingClose = ref(false)

const allProjects = useAllProjects(true)
const { byProjectSlug } = useSettingsSummary()

const projects = computed<Project[]>(() =>
    allProjects.value.length > 0 ? allProjects.value : (page.props.projects ?? []),
)

const addingProject = computed(() => settingsSection.value === 'add-project')

const selectedProject = computed<Project | null>(() => {
    if (!settingsProjectSlug.value) return null
    return projects.value.find(p => p.slug === settingsProjectSlug.value) ?? null
})

const scope = computed<SettingsScope>(() => (selectedProject.value ? 'project' : 'global'))
const groups = computed(() => getGroupsForScope(scope.value))
const activeSection = computed(() => findSection(scope.value, settingsSection.value))

watch(
    () => formStore.dirty,
    isDirty => {
        if (!isDirty) confirmingClose.value = false
    },
)

function selectGlobal() {
    confirmingClose.value = false
    layout.openSettings(DEFAULT_SECTION_BY_SCOPE.global, null)
}

function selectProject(project: Project) {
    confirmingClose.value = false
    layout.openSettings(DEFAULT_SECTION_BY_SCOPE.project, project.slug)
}

function selectSection(id: string) {
    confirmingClose.value = false
    layout.openSettings(id, selectedProject.value?.slug ?? null)
}

function openAddProject() {
    confirmingClose.value = false
    layout.openSettings('add-project', null)
}

function onProjectCreated(project: Project) {
    confirmingClose.value = false
    layout.openSettings(DEFAULT_SECTION_BY_SCOPE.project, project.slug)
}

function onCancelAddProject() {
    confirmingClose.value = false
    layout.openSettings(DEFAULT_SECTION_BY_SCOPE.global, null)
}

function requestClose() {
    if (formStore.dirty) {
        confirmingClose.value = true
        return
    }
    layout.closeSettings()
}

function keepEditing() {
    confirmingClose.value = false
}

function discardAndClose() {
    formStore.discardAll()
    confirmingClose.value = false
    layout.closeSettings()
}

async function saveAndClose() {
    await formStore.saveAll()
    if (!formStore.dirty && formStore.saveState !== 'error') {
        confirmingClose.value = false
        layout.closeSettings()
    }
}

function hasNestedDialog(): boolean {
    const dialogs = document.querySelectorAll('[role="dialog"], [aria-modal="true"], dialog[open]')
    for (const el of dialogs) {
        if (el !== dialogEl.value) return true
    }
    return false
}

function isEditableOrNestedDialogTarget(target: EventTarget | null): boolean {
    if (hasNestedDialog()) return true
    if (!(target instanceof HTMLElement)) return false
    const tag = target.tagName
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target.isContentEditable) {
        return true
    }
    const editableAncestor = target.closest('[contenteditable=""], [contenteditable="true"]')
    if (editableAncestor) return true
    const dialogAncestor = target.closest('[role="dialog"], [aria-modal="true"], dialog')
    return Boolean(dialogAncestor && dialogAncestor !== dialogEl.value)
}

function onKeyDown(event: KeyboardEvent) {
    if (event.key !== 'Escape' || event.defaultPrevented) return
    if (isEditableOrNestedDialogTarget(event.target)) return
    event.preventDefault()
    requestClose()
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
    <div
        class="fixed inset-0 bg-black/40 flex items-center justify-center z-[200] p-4"
        data-testid="settings-backdrop"
        @click.self="requestClose"
    >
        <div
            ref="dialogEl"
            role="dialog"
            aria-modal="true"
            aria-label="Settings"
            data-testid="settings-modal"
            class="bg-white border border-[#E2E0DA] rounded-xl shadow-2xl w-full max-w-[1280px] h-[min(860px,calc(100vh-32px))] flex flex-col overflow-hidden text-[#1F1F1E]"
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
                    @exit="requestClose"
                />

                <div
                    class="flex-1 min-w-0 min-h-0 flex flex-col overflow-hidden bg-white"
                    :data-pane="addingProject ? 'add-project' : activeSection.id"
                >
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

            <SettingsFooter
                :confirming-close="confirmingClose"
                @keep-editing="keepEditing"
                @discard-and-close="discardAndClose"
                @save-and-close="saveAndClose"
            />
        </div>
    </div>
</template>
