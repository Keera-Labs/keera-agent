<script setup lang="ts">
import type { Project } from '@/types/type'
import type { SettingsScope, SettingsSectionDefinition } from './registry'

defineProps<{
    scope: SettingsScope
    project: Project | null
    section: SettingsSectionDefinition
}>()
</script>

<template>
    <div
        data-testid="settings-section-placeholder"
        class="flex-1 min-h-0 overflow-y-auto px-9 py-7 flex flex-col gap-3"
    >
        <div class="flex flex-col gap-1">
            <h2 class="m-0 text-[20px] font-bold tracking-[-0.01em] text-[#1F1F1E]">
                {{ section.label }}
            </h2>
            <p class="m-0 text-ui-13 text-[#6B6A66]">
                {{ scope === 'project' && project ? `Settings for ${project.name}` : 'Settings for All projects' }}
            </p>
        </div>
        <div class="mt-4 rounded-xl border border-dashed border-[#DEDCD6] bg-[#FAFAF8] px-6 py-10 text-center text-ui-13 text-[#6B6A66]">
            {{ section.description ?? 'This section is coming soon.' }}
        </div>
    </div>
</template>
