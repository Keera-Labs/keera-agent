<script setup lang="ts">
import { useQueryCache } from '@pinia/colada'
import { ArrowDown, ArrowUp, Ellipsis, History, RefreshCw } from '@lucide/vue'
import { computed, ref } from 'vue'
import { useGitBase } from '@/composables/useGitBase'
import { useGitWorktree } from '@/composables/useGitWorktree'
import {
    gitKeys, useGitActions, useGitBranchChanges, useGitCommits, useGitStatus, useGitWorktreeChanges, type GitPaths,
} from '@/queries/gitQuery'
import { useToastStore } from '@/stores/toastStore'
import type { Project } from '@/types/type'
import BasePicker from './BasePicker.vue'
import PanelMenu from './PanelMenu.vue'
import { menuItemClass } from './sourceControl'
import WorktreePicker from './WorktreePicker.vue'

const props = defineProps<{
    project: Project
    actions?: ReturnType<typeof useGitActions>
}>()

const projectId = () => props.project.id
const { worktrees, selected: selectedWorktree, target, select: selectWorktree } = useGitWorktree(projectId)
const { status } = useGitStatus(target)
const isRepo = computed(() => status.value?.is_repo === true)
const hasCommits = computed(() => isRepo.value && status.value?.has_commits === true)
const comparisonBase = useGitBase(projectId, target, hasCommits)
const branchQuery = useGitBranchChanges(target, comparisonBase.base, () => isRepo.value && comparisonBase.ready.value)
const comparedBase = computed(() => branchQuery.data.value?.base ?? null)
const worktreeChangesQuery = useGitWorktreeChanges(projectId, isRepo)
const worktreeChanges = computed(() => worktreeChangesQuery.data.value ?? {})

const ownActions = props.actions ? null : useGitActions(target)
const actions = props.actions ?? ownActions!
const toast = useToastStore()

const historyOpen = ref(false)
const commitsQuery = useGitCommits(target, historyOpen)

const branchLabel = computed(() => {
    if (!status.value) return ''
    return status.value.detached ? `detached @ ${status.value.head?.slice(0, 7)}` : status.value.branch ?? 'no branch'
})
const branchTitle = computed(() =>
    status.value?.upstream ? `${status.value.branch} → ${status.value.upstream}` : branchLabel.value,
)

const staged = computed(() => status.value?.staged ?? [])
const changes = computed(() => status.value?.changes ?? [])
const onBranch = computed(() => !!status.value?.branch && !status.value.detached)
const canPush = computed(() => onBranch.value && !!status.value?.has_commits && !actions.isBusy.value)

async function run(action: () => Promise<unknown>) {
    actions.resetErrors()
    try {
        await action()
    } catch (error) {
        if (ownActions && error instanceof Error) toast.show(error.message)
    }
}

const setStaged = (shouldStage: boolean, paths: string[] | 'all') => {
    const payload: GitPaths = paths === 'all' ? { all: true } : { paths }
    return run(() => (shouldStage ? actions.stage : actions.unstage).mutateAsync(payload))
}

const push = () => run(() => actions.push.mutateAsync())

const queryCache = useQueryCache()
const refreshing = ref(false)
async function refresh() {
    refreshing.value = true
    try {
        await queryCache.invalidateQueries({ key: gitKeys.project(projectId()) })
    } finally {
        refreshing.value = false
    }
}

const formatDate = (iso: string) => new Date(iso).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })

const headerButton = 'p-1 rounded text-zinc-400 hover:text-zinc-700 hover:bg-zinc-200/70 transition-colors cursor-pointer disabled:text-zinc-300 disabled:cursor-default disabled:hover:bg-transparent'
</script>

<template>
    <div
        data-testid="worktree-header"
        class="relative flex items-center gap-2 h-12 px-3 shrink-0 border-b border-stroke text-ui-12 text-zinc-700"
    >
        <WorktreePicker
            v-if="status?.is_repo"
            class="min-w-0 flex-1"
            :worktrees="worktrees"
            :selected="selectedWorktree"
            :branch-label="branchLabel"
            :title="branchTitle"
            :changes="worktreeChanges"
            @select="selectWorktree"
        />
        <span v-else class="flex-1" />
        <span
            v-if="status?.ahead || status?.behind"
            class="shrink-0 flex items-center gap-1 font-mono text-ui-11 text-zinc-500"
            :title="`${status.ahead} to push, ${status.behind} to pull`"
        >
            <span v-if="status.ahead" class="flex items-center"><ArrowUp :size="11" />{{ status.ahead }}</span>
            <span v-if="status.behind" class="flex items-center"><ArrowDown :size="11" />{{ status.behind }}</span>
        </span>

        <div class="flex items-center shrink-0">
            <PanelMenu v-model:open="historyOpen" label="Recent commits" menu-class="w-56 max-h-80 overflow-y-auto">
                <template #trigger="{ toggle: toggleHistory }">
                    <button type="button" :class="headerButton" title="Recent commits" aria-label="Recent commits" :disabled="!isRepo" @click="toggleHistory">
                        <History :size="14" />
                    </button>
                </template>
                <p v-if="!status?.has_commits" class="px-3 py-2 text-zinc-400">No commits yet</p>
                <p v-else-if="commitsQuery.isLoading.value" class="px-3 py-2 text-zinc-400">Loading…</p>
                <p v-else-if="commitsQuery.error.value" class="px-3 py-2 text-danger">{{ commitsQuery.error.value.message }}</p>
                <template v-else>
                    <div v-for="entry in commitsQuery.data.value" :key="entry.sha" class="px-3 py-1.5" :title="entry.sha">
                        <p class="truncate text-zinc-800">{{ entry.subject }}</p>
                        <p class="text-ui-11 text-zinc-400">
                            <span class="font-mono">{{ entry.short_sha }}</span> · {{ entry.author }} · {{ formatDate(entry.date) }}
                        </p>
                    </div>
                </template>
            </PanelMenu>

            <PanelMenu label="More actions">
                <template #trigger="{ toggle: toggleMore }">
                    <button type="button" :class="headerButton" title="More actions" aria-label="More actions" :disabled="!isRepo" @click="toggleMore">
                        <Ellipsis :size="14" />
                    </button>
                </template>
                <template #default="{ close }">
                    <button type="button" role="menuitem" :class="menuItemClass" :disabled="!changes.length || actions.isBusy.value" @click="close(); setStaged(true, 'all')">
                        Stage all changes
                    </button>
                    <button type="button" role="menuitem" :class="menuItemClass" :disabled="!staged.length || actions.isBusy.value" @click="close(); setStaged(false, 'all')">
                        Unstage all changes
                    </button>
                    <button type="button" role="menuitem" :class="menuItemClass" :disabled="!canPush" @click="close(); push()">
                        Push
                    </button>
                </template>
            </PanelMenu>

            <button
                type="button"
                data-testid="refresh-source-control"
                aria-label="Refresh source control"
                title="Refresh"
                :aria-busy="refreshing"
                :disabled="refreshing"
                :class="headerButton"
                @click="refresh"
            >
                <RefreshCw :size="14" :class="refreshing && 'animate-spin'" />
            </button>
        </div>

        <BasePicker
            v-if="hasCommits && branchQuery.data.value"
            class="min-w-0 shrink-0"
            :branches="comparisonBase.branches.value"
            :current="comparedBase"
            :default-base="comparisonBase.defaultBase.value"
            @select="comparisonBase.select"
        />
    </div>
</template>
