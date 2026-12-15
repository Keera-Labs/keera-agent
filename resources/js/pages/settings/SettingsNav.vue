<script setup lang="ts">
import type { ProjectSettingsSummary } from '@/queries/settingsSummaryQuery'
import type { Project } from '@/types/type'
import type { SettingsNavGroup, SettingsScope } from './registry'
import ScopeSwitcher from './ScopeSwitcher.vue'

const props = defineProps<{
    scope: SettingsScope
    groups: SettingsNavGroup[]
    activeSectionId: string
    addingProject: boolean
    projects: Project[]
    selectedProject: Project | null
    summaryBySlug: Map<string, ProjectSettingsSummary>
}>()

const emit = defineEmits<{
    selectSection: [sectionId: string]
    selectGlobal: []
    selectProject: [project: Project]
    addProject: []
    exit: []
}>()

function sectionNote(summaryKey?: string): string {
    if (props.scope !== 'project' || !props.selectedProject || !summaryKey) return ''
    const count = props.summaryBySlug.get(props.selectedProject.slug)?.sections?.[summaryKey] ?? 0
    return count > 0 ? `${count} custom` : ''
}
</script>

<template>
    <nav
        aria-label="Settings sections"
        data-testid="settings-nav"
        class="shrink-0 w-[232px] flex flex-col gap-0.5 px-2.5 py-[18px] bg-[#FAFAF8] border-r border-[#EEECE7] overflow-y-auto"
    >
        <div class="flex items-center gap-2 px-2.5 pb-3.5">
            <strong class="flex-1 text-[15px] font-bold text-[#1F1F1E]">Settings</strong>
            <button
                type="button"
                data-testid="settings-esc-button"
                aria-label="Close settings"
                title="Close settings (ESC)"
                class="text-[11px] text-[#6B6A66] border border-[#E2E0DA] rounded-[4px] px-[5px] py-px bg-transparent hover:bg-white cursor-pointer"
                @click="emit('exit')"
            >
                ESC
            </button>
        </div>

        <ScopeSwitcher
            :projects="projects"
            :selected-project="selectedProject"
            :adding-project="addingProject"
            :summary-by-slug="summaryBySlug"
            @select-global="emit('selectGlobal')"
            @select-project="project => emit('selectProject', project)"
            @add-project="emit('addProject')"
        />

        <template v-for="(group, groupIndex) in groups" :key="`${group.scope}-${group.id}`">
            <span
                :data-testid="`settings-nav-group-${group.id}`"
                :class="[
                    'flex items-center gap-[7px] px-2.5 pt-2 pb-1 text-[12px] font-bold text-[#1F1F1E]',
                    groupIndex === 0 ? 'mt-1 mb-1' : 'mt-4 mb-1 border-t border-[#ECEAE5]',
                ]"
            >
                <span
                    class="w-2 h-2 rounded-[3px] shrink-0"
                    :style="{ backgroundColor: group.color }"
                />
                {{ group.label }}
            </span>

            <button
                v-for="section in group.sections"
                :key="`${section.scope}-${section.id}`"
                type="button"
                :data-section="section.id"
                :aria-current="!addingProject && activeSectionId === section.id ? 'page' : undefined"
                :class="[
                    'flex items-center gap-[9px] w-full min-h-9 px-2.5 border-0 rounded-[8px] text-[13px] text-left cursor-pointer transition-colors',
                    !addingProject && activeSectionId === section.id
                        ? 'bg-white text-[#1F1F1E] font-semibold shadow-[0_1px_2px_rgba(20,20,19,0.08),0_0_0_1px_#E7E5E0]'
                        : 'bg-transparent text-[#3D3C39] hover:bg-black/[0.03]',
                ]"
                @click="emit('selectSection', section.id)"
            >
                <span
                    :class="[
                        'shrink-0 w-6 h-6 rounded-[7px] inline-flex items-center justify-center',
                        !addingProject && activeSectionId === section.id
                            ? 'bg-[#1F1F1E] text-white shadow-[0_1px_2px_rgba(20,20,19,0.15)]'
                            : 'bg-[#EFEEEA] text-[#5F5E5A]',
                    ]"
                >
                    <svg
                        width="14"
                        height="14"
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        stroke-width="2"
                        stroke-linecap="round"
                        stroke-linejoin="round"
                        aria-hidden="true"
                    >
                        <path :d="section.iconPath" />
                    </svg>
                </span>
                <span class="flex-1 min-w-0 truncate">{{ section.label }}</span>
                <span
                    v-if="sectionNote(section.summaryKey)"
                    :data-testid="`settings-nav-custom-${section.id}`"
                    class="shrink-0 text-[11px] text-[#8A4A0A]"
                >
                    {{ sectionNote(section.summaryKey) }}
                </span>
            </button>
        </template>
    </nav>
</template>
