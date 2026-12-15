<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import McpServerFormModal from '@/pages/settings/McpServerFormModal.vue'
import type { SettingsScope, SettingsSectionDefinition } from '@/pages/settings/registry'
import {
    formatMcpCommand,
    isMcpServerConfigured,
    MCP_PROVIDERS,
    useGlobalMcpServers,
    type McpProvider,
    type McpServer,
    type McpServerStorePayload,
} from '@/queries/mcpServersQuery'
import type { Project } from '@/types/type'

defineProps<{
    scope: SettingsScope
    project: Project | null
    section: SettingsSectionDefinition
}>()

const { servers, isLoading, createServer, updateServer, deleteServer } = useGlobalMcpServers()

const modalOpen = ref(false)
const modalMode = ref<'create' | 'edit'>('create')
const editingServer = ref<McpServer | null>(null)
const actionError = ref('')
const openMenuId = ref<number | null>(null)

function openCreateModal() {
    actionError.value = ''
    modalMode.value = 'create'
    editingServer.value = null
    modalOpen.value = true
}

function openEditModal(server: McpServer) {
    actionError.value = ''
    openMenuId.value = null
    modalMode.value = 'edit'
    editingServer.value = server
    modalOpen.value = true
}

function closeModal() {
    modalOpen.value = false
    editingServer.value = null
    actionError.value = ''
}

function toggleMenu(id: number) {
    openMenuId.value = openMenuId.value === id ? null : id
}

function onDocumentClick(event: MouseEvent) {
    const target = event.target as HTMLElement | null
    if (!target?.closest('[data-mcp-menu]')) {
        openMenuId.value = null
    }
}

onMounted(() => document.addEventListener('click', onDocumentClick))
onBeforeUnmount(() => document.removeEventListener('click', onDocumentClick))

async function handleSubmit(payload: McpServerStorePayload) {
    actionError.value = ''
    try {
        if (modalMode.value === 'edit' && editingServer.value) {
            await updateServer.mutateAsync({ id: editingServer.value.id, payload })
        } else {
            await createServer.mutateAsync(payload)
        }
        closeModal()
    } catch (err) {
        actionError.value = err instanceof Error ? err.message : 'Failed to save MCP server'
    }
}

async function toggleEnabled(server: McpServer) {
    actionError.value = ''
    try {
        await updateServer.mutateAsync({
            id: server.id,
            payload: { enabled: !server.enabled },
        })
    } catch (err) {
        actionError.value = err instanceof Error ? err.message : 'Failed to update MCP server'
    }
}

async function toggleProvider(server: McpServer, provider: McpProvider) {
    actionError.value = ''
    const has = server.providers.includes(provider)
    const next = has
        ? server.providers.filter(p => p !== provider)
        : [...server.providers, provider]
    try {
        await updateServer.mutateAsync({
            id: server.id,
            payload: { providers: next },
        })
    } catch (err) {
        actionError.value = err instanceof Error ? err.message : 'Failed to update providers'
    }
}

async function handleDelete(server: McpServer) {
    actionError.value = ''
    openMenuId.value = null
    try {
        await deleteServer.mutateAsync(server.id)
    } catch (err) {
        actionError.value = err instanceof Error ? err.message : 'Failed to delete MCP server'
    }
}

function statusMeta(server: McpServer) {
    if (!server.enabled) {
        return { label: 'Off', dotClass: 'bg-[#B5B3AD]', textClass: 'text-[#9A9893]' }
    }
    if (!isMcpServerConfigured(server)) {
        return { label: 'Can’t start', dotClass: 'bg-[#B42318]', textClass: 'text-[#B42318]' }
    }
    return { label: 'Running', dotClass: 'bg-[#237A2F]', textClass: 'text-[#237A2F]' }
}
</script>

<template>
    <div class="flex-1 min-w-0 overflow-auto px-9 pt-[26px] pb-[30px]" data-testid="global-mcp-section">
        <div class="max-w-[760px] flex flex-col gap-[22px]">
            <div class="flex items-end gap-4">
                <div class="flex-1 flex flex-col gap-1">
                    <h2 class="m-0 text-[20px] font-bold tracking-[-0.01em] text-[#1F1F1E]">
                        MCP servers
                    </h2>
                    <span class="text-[13px] text-[#6B6A66]">
                        Tools agents can use. Keera writes them into each provider’s config, so you set them up once.
                    </span>
                </div>
                <button
                    type="button"
                    data-testid="add-global-mcp-btn"
                    class="h-[34px] px-3.5 border-0 rounded-lg bg-[#1F1F1E] text-white text-[13px] font-semibold cursor-pointer hover:bg-[#323230]"
                    @click="openCreateModal"
                >
                    + Add server
                </button>
            </div>

            <p v-if="actionError && !modalOpen" class="m-0 text-[12.5px] text-[#B42318]">
                {{ actionError }}
            </p>

            <div v-if="isLoading" class="text-[13px] text-[#9A9893]">Loading…</div>

            <div
                v-else-if="servers.length === 0"
                data-testid="global-mcp-empty"
                class="border border-dashed border-[#D6D4CE] rounded-xl py-10 px-6 text-center text-[13px] text-[#6B6A66]"
            >
                No MCP servers configured yet. Add one to share it across providers and projects.
            </div>

            <div v-else class="flex flex-col border border-[#EEECE7] rounded-xl">
                <div
                    v-for="(server, index) in servers"
                    :key="server.id"
                    :data-testid="`global-mcp-row-${server.name}`"
                    :class="[
                        'flex items-start gap-3.5 px-4 py-3.5',
                        index > 0 ? 'border-t border-[#F0EEEA]' : '',
                        server.enabled ? '' : 'opacity-65',
                    ]"
                >
                    <span
                        class="flex-none w-[34px] h-[34px] rounded-[9px] inline-flex items-center justify-center bg-[#F2F1EE] text-[#3D3C39] font-extrabold text-[13px]"
                    >
                        {{ server.name.slice(0, 1).toUpperCase() }}
                    </span>

                    <div class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <div class="flex items-center gap-2">
                            <strong class="text-[14px] font-semibold text-[#1F1F1E]">{{ server.name }}</strong>
                            <span :class="['w-[7px] h-[7px] rounded-full', statusMeta(server).dotClass]" />
                            <span :class="['text-[12px]', statusMeta(server).textClass]">
                                {{ statusMeta(server).label }}
                            </span>
                        </div>

                        <span class="font-mono text-[12px] text-[#6B6A66] truncate">
                            {{ formatMcpCommand(server) }}
                        </span>

                        <div class="flex items-center gap-1.5 mt-1 text-[12px] text-[#6B6A66]">
                            <span>Used by</span>
                            <button
                                v-for="pv in MCP_PROVIDERS"
                                :key="pv.id"
                                type="button"
                                :aria-pressed="server.providers.includes(pv.id)"
                                :data-testid="`mcp-provider-${server.name}-${pv.id}`"
                                :class="[
                                    'h-6 px-2 rounded-md text-[12px] cursor-pointer transition-colors',
                                    server.providers.includes(pv.id)
                                        ? 'border border-[#1F1F1E] bg-[#1F1F1E] text-white'
                                        : 'border border-[#DEDCD6] bg-white text-[#6B6A66]',
                                ]"
                                @click="toggleProvider(server, pv.id)"
                            >
                                {{ pv.label }}
                            </button>
                        </div>
                    </div>

                    <button
                        type="button"
                        role="switch"
                        :aria-checked="server.enabled"
                        :aria-label="`Turn on ${server.name}`"
                        :data-testid="`mcp-toggle-${server.name}`"
                        :class="[
                            'relative flex-none w-9 h-5 rounded-full border-0 transition-colors cursor-pointer mt-0.5',
                            server.enabled ? 'bg-[#1F1F1E]' : 'bg-[#D6D4CE]',
                        ]"
                        @click="toggleEnabled(server)"
                    >
                        <span
                            :class="[
                                'block w-4 h-4 rounded-full bg-white shadow-xs transition-transform',
                                server.enabled ? 'translate-x-[18px]' : 'translate-x-[2px]',
                            ]"
                        />
                    </button>

                    <div class="relative flex-none" data-mcp-menu>
                        <button
                            type="button"
                            :aria-label="`More for ${server.name}`"
                            :data-testid="`mcp-more-${server.name}`"
                            class="w-7 h-7 border-0 rounded-[7px] bg-transparent text-[#9A9893] hover:bg-[#F2F1EE] hover:text-[#1F1F1E] cursor-pointer"
                            @click.stop="toggleMenu(server.id)"
                        >
                            ⋯
                        </button>
                        <div
                            v-if="openMenuId === server.id"
                            class="absolute right-0 top-8 z-20 min-w-[120px] rounded-lg border border-[#E2E0DA] bg-white shadow-lg py-1 flex flex-col"
                        >
                            <button
                                type="button"
                                class="px-3 py-1.5 text-left text-[12.5px] text-[#1F1F1E] hover:bg-[#F2F1EE] cursor-pointer"
                                @click="openEditModal(server)"
                            >
                                Edit
                            </button>
                            <button
                                type="button"
                                class="px-3 py-1.5 text-left text-[12.5px] text-[#B42318] hover:bg-[#FEF3F2] cursor-pointer"
                                @click="handleDelete(server)"
                            >
                                Delete
                            </button>
                        </div>
                    </div>
                </div>
            </div>

            <p class="m-0 text-[12.5px] text-[#6B6A66]">
                Projects can turn servers off or add their own in the project’s MCP page.
            </p>
        </div>

        <McpServerFormModal
            :open="modalOpen"
            :mode="modalMode"
            scope="global"
            :initial="editingServer"
            :submitting="createServer.isLoading.value || updateServer.isLoading.value"
            :error="actionError"
            @close="closeModal"
            @submit="handleSubmit"
        />
    </div>
</template>
