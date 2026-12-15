<script setup lang="ts">
import CommandsPanel from '@/components/commands/CommandsPanel.vue'
import type { Project } from '@/types/type'

defineProps<{
    project: Project | null
}>()
</script>

<template>
    <div v-if="!project" data-testid="project-commands-empty" class="flex-1 flex items-center justify-center text-[#6B6A66] text-ui-13">
        Select a project to manage its commands.
    </div>
    <CommandsPanel v-else :key="project.id" :project-id="project.id" />
</template>
