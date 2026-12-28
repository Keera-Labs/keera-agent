<script setup lang="ts">
import { color } from '@/tokens'
import Icon from '@/components/ui/Icon.vue'
import { avatarColor } from './helpers'
import type { DashboardWorkingAgent } from './types'

defineProps<{ agent: DashboardWorkingAgent }>()
</script>

<template>
    <div class="bg-surface border border-stroke rounded-md p-[14px] flex flex-col gap-2.5">
        <div class="flex items-center gap-2.5">
            <span
                class="w-[34px] h-[34px] rounded-md shrink-0 text-white text-ui-12 font-bold flex items-center justify-center font-mono"
                :style="{ background: avatarColor(agent.agentType, agent.name) }"
            >{{ agent.initials }}</span>
            <div class="flex-1 min-w-0">
                <div class="text-zinc-900 text-ui-13 font-semibold truncate">{{ agent.name }}</div>
                <div class="text-zinc-500 text-ui-11 truncate">{{ agent.role }}</div>
            </div>
            <span class="flex items-center gap-1 shrink-0 text-ui-10 font-semibold py-0.5 px-2 rounded-lg bg-[rgba(63,185,80,0.1)] border border-[rgba(63,185,80,0.3)] text-success">
                <span class="w-1.5 h-1.5 rounded-full bg-success" />
                Active
            </span>
        </div>
        <div class="text-zinc-700 text-ui-12 leading-normal">
            {{ agent.description }}
        </div>
        <div class="flex items-center gap-1.5 text-zinc-400 text-ui-11 font-mono">
            <Icon name="folder" :size="11" :color="color.textFaint" class="shrink-0" />
            <span class="truncate">{{ agent.project }}</span>
            <span>·</span>
            <span>{{ agent.elapsed }}</span>
        </div>
    </div>
</template>
