<script setup lang="ts">
import { ref } from 'vue'
import AgentsTab from '@/layouts/settings/AgentsTab.vue'
import DefaultPermissionsTab from './DefaultPermissionsTab.vue'
import TemplatesTab from './TemplatesTab.vue'

type SubTab = 'agents' | 'templates' | 'permissions'

const SUB_TABS: { id: SubTab; label: string }[] = [
    { id: 'agents', label: 'Agents & Remote Control' },
    { id: 'templates', label: 'Agent Templates' },
    { id: 'permissions', label: 'Default Permissions' },
]

const activeTab = ref<SubTab>('agents')
</script>

<template>
    <div class="flex-1 min-h-0 flex flex-col overflow-hidden" data-testid="legacy-agents-section">
        <div class="flex gap-1 px-9 pt-5 pb-3 border-b border-[#EEECE7] shrink-0">
            <button
                v-for="tab in SUB_TABS"
                :key="tab.id"
                type="button"
                :data-agents-subtab="tab.id"
                :class="[
                    'rounded-lg text-ui-12 py-1.5 px-3 cursor-pointer border transition-colors',
                    activeTab === tab.id
                        ? 'bg-[#FAFAF8] border-[#E2E0DA] text-[#1F1F1E] font-semibold'
                        : 'bg-transparent border-transparent text-[#6B6A66] hover:text-[#1F1F1E]',
                ]"
                @click="activeTab = tab.id"
            >
                {{ tab.label }}
            </button>
        </div>
        <AgentsTab v-if="activeTab === 'agents'" />
        <TemplatesTab v-else-if="activeTab === 'templates'" />
        <DefaultPermissionsTab v-else />
    </div>
</template>
