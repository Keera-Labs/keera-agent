<script setup lang="ts">
import { GitCommitHorizontal } from '@lucide/vue'
import { computed } from 'vue'
import { useGitActions, useGitStatus, type GitTarget } from '@/queries/gitQuery'

const props = defineProps<{ projectId: number }>()

const target = computed<GitTarget>(() => ({ projectId: props.projectId, worktree: null }))
const { status } = useGitStatus(target)
const { initialCommit } = useGitActions(target)

const visible = computed(() => status.value?.is_repo === true && !status.value.has_commits)
const subject = computed(() => (status.value?.has_history ? 'This branch' : 'This repository'))
const error = computed(() => initialCommit.error.value?.message ?? null)

async function create() {
    initialCommit.reset()
    try {
        await initialCommit.mutateAsync()
    } catch {}
}
</script>

<template>
    <div
        v-if="visible"
        data-testid="no-commits-notice"
        class="flex items-start gap-2.5 px-3 py-2.5 rounded-lg border border-stroke bg-surface text-ui-12 text-zinc-600"
    >
        <GitCommitHorizontal :size="16" class="mt-0.5 shrink-0 text-zinc-400" />
        <div class="min-w-0 flex-1 space-y-1.5">
            <p class="font-medium text-zinc-700">{{ subject }} has no commits yet</p>
            <p>
                Make an initial commit to enable agent worktrees and diffs.
                <template v-if="status?.branch">The empty commit is made on <span class="font-mono">{{ status.branch }}</span>; no files are staged.</template>
            </p>
            <p v-if="error" role="alert" data-testid="no-commits-error" class="text-danger">{{ error }}</p>
            <button
                type="button"
                data-testid="create-initial-commit"
                class="h-7 px-2.5 rounded-md border border-stroke bg-white text-ui-12 font-medium cursor-pointer hover:bg-black/[0.04] disabled:opacity-50 disabled:cursor-default"
                :disabled="initialCommit.isLoading.value"
                @click="create"
            >
                {{ initialCommit.isLoading.value ? 'Creating…' : 'Create initial commit' }}
            </button>
        </div>
    </div>
</template>
