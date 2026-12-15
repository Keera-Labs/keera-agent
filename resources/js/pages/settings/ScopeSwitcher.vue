<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import type { ProjectSettingsSummary } from '@/queries/settingsSummaryQuery'
import type { Project } from '@/types/type'
import { projectTileColors, projectTileLetter } from './projectTile'

const props = defineProps<{
    projects: Project[]
    selectedProject: Project | null
    addingProject: boolean
    summaryBySlug: Map<string, ProjectSettingsSummary>
}>()

const emit = defineEmits<{
    selectGlobal: []
    selectProject: [project: Project]
    addProject: []
}>()

const open = ref(false)
const root = ref<HTMLElement | null>(null)

const scopeName = computed(() => {
    if (props.addingProject) return 'Add project'
    return props.selectedProject ? props.selectedProject.name : 'All projects'
})

const scopeLetter = computed(() => {
    if (props.addingProject) return '+'
    return props.selectedProject ? projectTileLetter(props.selectedProject.name) : '∗'
})

const scopeTileStyle = computed(() => {
    if (props.addingProject) {
        return { backgroundColor: '#F2F1EE', color: '#3D3C39' }
    }
    if (!props.selectedProject) {
        return { backgroundColor: '#1F1F1E', color: '#FFFFFF' }
    }
    const colors = projectTileColors(props.selectedProject.slug, props.selectedProject.color)
    return { backgroundColor: colors.bg, color: colors.fg }
})

function customCountLabel(slug: string): string {
    const count = props.summaryBySlug.get(slug)?.custom_count ?? 0
    return count > 0 ? `${count} custom` : ''
}

function projectTileStyle(project: Project) {
    const colors = projectTileColors(project.slug, project.color)
    return { backgroundColor: colors.bg, color: colors.fg }
}

function toggle() {
    open.value = !open.value
}

function pickGlobal() {
    open.value = false
    emit('selectGlobal')
}

function pickProject(project: Project) {
    open.value = false
    emit('selectProject', project)
}

function pickAddProject() {
    open.value = false
    emit('addProject')
}

function onDocumentClick(event: MouseEvent) {
    if (!open.value) return
    if (root.value && event.target instanceof Node && !root.value.contains(event.target)) {
        open.value = false
    }
}

function onDocumentKeyDown(event: KeyboardEvent) {
    if (event.key === 'Escape' && open.value) {
        event.stopImmediatePropagation()
        event.preventDefault()
        open.value = false
    }
}

onMounted(() => {
    document.addEventListener('mousedown', onDocumentClick)
    window.addEventListener('keydown', onDocumentKeyDown, true)
})

onBeforeUnmount(() => {
    document.removeEventListener('mousedown', onDocumentClick)
    window.removeEventListener('keydown', onDocumentKeyDown, true)
})
</script>

<template>
    <div ref="root" class="relative pb-3">
        <button
            type="button"
            data-testid="settings-scope-trigger"
            aria-haspopup="listbox"
            :aria-expanded="open"
            aria-label="Settings for"
            class="flex items-center gap-[9px] w-full h-11 px-2.5 border border-[#DEDCD6] rounded-[9px] bg-white text-left cursor-pointer hover:border-[#C9C7C1] transition-colors"
            @click="toggle"
        >
            <span
                class="shrink-0 w-6 h-6 rounded-[6px] inline-flex items-center justify-center text-[12px] font-extrabold"
                :style="scopeTileStyle"
            >
                {{ scopeLetter }}
            </span>
            <span class="flex-1 min-w-0 flex flex-col leading-[1.2]">
                <span class="text-[11px] text-[#6B6A66]">Settings for</span>
                <strong class="text-[13px] font-semibold text-[#1F1F1E] truncate">{{ scopeName }}</strong>
            </span>
            <span aria-hidden="true" class="text-[#6B6A66] text-[12px]">▾</span>
        </button>

        <div
            v-if="open"
            role="listbox"
            aria-label="Settings scope"
            data-testid="settings-scope-menu"
            class="absolute z-20 top-12 left-0 right-0 flex flex-col gap-0.5 p-1.5 bg-white border border-[#E2E0DA] rounded-[10px] shadow-[0_10px_28px_rgba(20,20,19,0.14)] max-h-[320px] overflow-y-auto"
        >
            <button
                type="button"
                role="option"
                data-testid="scope-option-global"
                :aria-selected="!selectedProject && !addingProject"
                :class="[
                    'flex items-center gap-[9px] w-full min-h-9 px-2.5 rounded-[8px] text-[13px] text-left cursor-pointer border-0',
                    !selectedProject && !addingProject
                        ? 'bg-[#FAFAF8] text-[#1F1F1E] font-semibold shadow-[0_0_0_1px_#E7E5E0]'
                        : 'bg-transparent text-[#3D3C39] hover:bg-[#FAFAF8]',
                ]"
                @click="pickGlobal"
            >
                <span class="shrink-0 w-5 h-5 rounded-[6px] inline-flex items-center justify-center text-[10px] font-extrabold bg-[#1F1F1E] text-white">
                    ∗
                </span>
                <span class="flex-1 truncate">All projects</span>
            </button>

            <button
                v-for="project in projects"
                :key="project.id"
                type="button"
                role="option"
                :data-testid="`scope-option-${project.slug}`"
                :aria-selected="selectedProject?.id === project.id && !addingProject"
                :class="[
                    'flex items-center gap-[9px] w-full min-h-9 px-2.5 rounded-[8px] text-[13px] text-left cursor-pointer border-0',
                    selectedProject?.id === project.id && !addingProject
                        ? 'bg-[#FAFAF8] text-[#1F1F1E] font-semibold shadow-[0_0_0_1px_#E7E5E0]'
                        : 'bg-transparent text-[#3D3C39] hover:bg-[#FAFAF8]',
                ]"
                @click="pickProject(project)"
            >
                <span
                    class="shrink-0 w-5 h-5 rounded-[6px] inline-flex items-center justify-center text-[10px] font-extrabold"
                    :style="projectTileStyle(project)"
                >
                    {{ projectTileLetter(project.name) }}
                </span>
                <span class="flex-1 truncate">{{ project.name }}</span>
                <span
                    v-if="customCountLabel(project.slug)"
                    :data-testid="`scope-custom-count-${project.slug}`"
                    class="shrink-0 text-[11px] text-[#8A4A0A]"
                >
                    {{ customCountLabel(project.slug) }}
                </span>
            </button>

            <div class="h-px my-1 mx-0.5 bg-[#EEECE7]" />

            <button
                type="button"
                data-testid="scope-add-project"
                class="h-8 px-2.5 border-0 rounded-[7px] bg-transparent text-[#3D3C39] hover:bg-[#FAFAF8] text-[13px] text-left cursor-pointer"
                @click="pickAddProject"
            >
                + Add project
            </button>
        </div>
    </div>
</template>
