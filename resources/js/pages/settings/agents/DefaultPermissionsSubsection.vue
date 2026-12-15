<script setup lang="ts">
import TagInput from '@/components/ui/TagInput.vue'
import { color } from '@/tokens'
import type { Project } from '@/types/type'

defineProps<{
    scope: 'global' | 'project'
    project: Project | null
    allow: string[]
    deny: string[]
    loading: boolean
    error: string
}>()

const emit = defineEmits<{
    'update:allow': [value: string[]]
    'update:deny': [value: string[]]
}>()
</script>

<template>
    <div
        data-testid="default-permissions-subsection"
        class="flex flex-col gap-5 max-w-[640px]"
    >
        <div class="flex flex-col gap-1">
            <h3 class="m-0 text-[20px] font-bold tracking-[-0.01em] text-[#1F1F1E]">
                {{ scope === 'project' && project ? `Permissions for ${project.name}` : 'Default Permissions' }}
            </h3>
            <p class="m-0 text-[13px] text-[#6B6A66] leading-[1.5]">
                <template v-if="scope === 'project' && project">
                    Allow/deny rules applied to agents in {{ project.name }}. Overrides global defaults for this project.
                </template>
                <template v-else>
                    Allow/deny rules applied globally to all projects and agents. Saving syncs to every project and agent.
                </template>
            </p>
        </div>

        <p v-if="error" data-testid="permissions-error" class="m-0 text-[12.5px] text-[#B42318]">
            {{ error }}
        </p>

        <div class="flex flex-col gap-1.5">
            <span class="text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">ALLOW</span>
            <TagInput
                :model-value="allow"
                :placeholder="loading ? '' : 'e.g. Bash(npm run *)'"
                :disabled="loading"
                :tag-color="color.success"
                @update:model-value="emit('update:allow', $event)"
            />
        </div>

        <div class="flex flex-col gap-1.5">
            <span class="text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">DENY</span>
            <TagInput
                :model-value="deny"
                :placeholder="loading ? '' : 'e.g. Bash(rm *)'"
                :disabled="loading"
                :tag-color="color.danger"
                @update:model-value="emit('update:deny', $event)"
            />
        </div>

        <p class="m-0 text-[12px] text-[#6B6A66] leading-[1.6]">
            Rules follow Claude Code syntax, e.g.
            <code class="font-mono text-[#1F1F1E] bg-[#F2F1EE] px-1 py-0.5 rounded">Bash(*)</code>,
            <code class="font-mono text-[#1F1F1E] bg-[#F2F1EE] px-1 py-0.5 rounded">Bash(npm run *)</code>,
            <code class="font-mono text-[#1F1F1E] bg-[#F2F1EE] px-1 py-0.5 rounded">Read</code>.
            Press Enter to add a rule. Leave both empty to rely on interactive prompts.
        </p>
    </div>
</template>
