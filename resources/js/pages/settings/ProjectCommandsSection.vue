<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Command } from '@/components/commands/types'
import { useCommands } from '@/queries/commandQuery'
import type { Project } from '@/types/type'
import ProjectCommandModal from './ProjectCommandModal.vue'

const props = defineProps<{
    project: Project | null
}>()

const query = useCommands(() => props.project?.id ?? null)
const commands = computed(() => query.data.value ?? [])

const modalOpen = ref(false)
const editingCommand = ref<Command | null>(null)

function nonEmptyLines(script: string): string[] {
    return script
        .split(/\r?\n/)
        .map(line => line.trim())
        .filter(Boolean)
}

function firstLine(script: string): string {
    return nonEmptyLines(script)[0] ?? 'No command yet'
}

function extraLineCount(script: string): number {
    return Math.max(0, nonEmptyLines(script).length - 1)
}

function openNew() {
    editingCommand.value = null
    modalOpen.value = true
}

function openEdit(command: Command) {
    editingCommand.value = command
    modalOpen.value = true
}

function closeModal() {
    modalOpen.value = false
    editingCommand.value = null
}
</script>

<template>
    <div
        v-if="!project"
        data-testid="project-commands-empty"
        class="flex-1 flex items-center justify-center text-[#6B6A66] text-[13px]"
    >
        Select a project to manage its commands.
    </div>

    <div
        v-else
        data-testid="project-commands-section"
        class="relative flex-1 min-w-0 min-h-0 flex flex-col"
    >
        <div class="shrink-0 flex flex-col gap-4 px-9 pt-[26px] border-b border-[#EEECE7]">
            <div class="flex items-center gap-3 pb-[18px]">
                <span class="flex-1 min-w-0 flex flex-col gap-1">
                    <h2 class="m-0 text-[20px] font-bold tracking-[-0.01em] text-[#1F1F1E]">Commands</h2>
                    <span class="text-[13px] text-[#6B6A66]">
                        Commands saved for this project. They show in the Commands tab.
                    </span>
                </span>
            </div>
        </div>

        <div class="flex-1 min-h-0 overflow-y-auto px-9 pt-2 pb-[30px]">
            <div class="flex flex-col gap-2.5 pt-[18px] max-w-[820px]">
                <div
                    v-if="query.error.value"
                    data-testid="commands-error"
                    class="px-4 py-6 border border-[#EAE8E3] rounded-[10px] bg-white text-center text-[13px] text-[#B42318]"
                >
                    Could not load commands.
                </div>

                <div
                    v-else-if="query.data.value === undefined"
                    data-testid="commands-loading"
                    class="px-4 py-6 border border-[#EAE8E3] rounded-[10px] bg-white text-center text-[13px] text-[#6B6A66]"
                >
                    Loading commands…
                </div>

                <template v-else>
                    <div
                        v-if="commands.length > 0"
                        data-testid="commands-list"
                        class="flex flex-col border border-[#EAE8E3] rounded-[10px] overflow-hidden bg-white"
                    >
                        <div
                            v-for="(cmd, index) in commands"
                            :key="cmd.id"
                            data-testid="command-row"
                            :class="index > 0 ? 'border-t border-[#F0EEEA]' : ''"
                        >
                            <button
                                type="button"
                                :aria-label="`Edit ${cmd.label || 'command'}`"
                                class="flex items-center gap-3.5 w-full min-h-[44px] px-3.5 border-0 bg-transparent text-left cursor-pointer hover:bg-[#FAFAF8] transition-colors"
                                @click="openEdit(cmd)"
                            >
                                <span class="shrink-0 w-[170px] text-[13px] font-semibold text-[#1F1F1E] truncate">
                                    {{ cmd.label || 'Untitled' }}
                                </span>
                                <span class="flex-1 min-w-0 font-mono text-[12px] text-[#6B6A66] truncate">
                                    {{ firstLine(cmd.command) }}
                                </span>
                                <span
                                    v-if="extraLineCount(cmd.command) > 0"
                                    data-testid="command-more-lines"
                                    class="shrink-0 text-[11.5px] text-[#9A9893]"
                                >
                                    +{{ extraLineCount(cmd.command) }} more
                                </span>
                                <span aria-hidden="true" class="shrink-0 text-[#9A9893] text-[13px]">›</span>
                            </button>
                        </div>
                    </div>

                    <div
                        v-else
                        data-testid="commands-empty"
                        class="px-4 py-6 border border-[#EAE8E3] rounded-[10px] bg-white text-center text-[13px] text-[#6B6A66]"
                    >
                        No commands saved for this project yet.
                    </div>

                    <button
                        type="button"
                        data-testid="add-command-button"
                        class="self-start mt-1 h-8 px-3 border border-dashed border-[#D6D4CE] rounded-[8px] bg-transparent text-[#3D3C39] text-[13px] cursor-pointer hover:bg-[#FAFAF8] hover:border-[#B5B3AD]"
                        @click="openNew"
                    >
                        + Add command
                    </button>

                    <span class="text-[12px] text-[#9A9893]">
                        Shows in the Commands tab of the sidebar.
                    </span>
                </template>
            </div>
        </div>

        <ProjectCommandModal
            v-if="modalOpen"
            :project-id="project.id"
            :command="editingCommand"
            @close="closeModal"
        />
    </div>
</template>
