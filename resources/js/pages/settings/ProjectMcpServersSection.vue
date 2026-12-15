<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import McpServerFormModal from '@/pages/settings/McpServerFormModal.vue'
import type { SettingsScope, SettingsSectionDefinition } from '@/pages/settings/registry'
import {
    formatMcpCommand,
    useProjectMcpServers,
    type McpServerStorePayload,
    type ProjectMcpServer,
} from '@/queries/mcpServersQuery'
import type { Project } from '@/types/type'

const props = defineProps<{
    scope: SettingsScope
    project: Project | null
    section: SettingsSectionDefinition
}>()

const projectId = computed(() => props.project?.id ?? null)
const { servers, isLoading, createServer, updateServer, deleteServer } =
    useProjectMcpServers(projectId)

const modalOpen = ref(false)
const modalMode = ref<'create' | 'edit'>('create')
const editingServer = ref<ProjectMcpServer | null>(null)
const actionError = ref('')
const openMenuId = ref<number | null>(null)

function openCreateModal() {
    actionError.value = ''
    modalMode.value = 'create'
    editingServer.value = null
    modalOpen.value = true
}

function openEditModal(server: ProjectMcpServer) {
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
    if (!target?.closest('[data-project-mcp-menu]')) {
        openMenuId.value = null
    }
}

onMounted(() => document.addEventListener('click', onDocumentClick))
onBeforeUnmount(() => document.removeEventListener('click', onDocumentClick))

async function handleSubmit(payload: McpServerStorePayload) {
    actionError.value = ''
    try {
        if (modalMode.value === 'edit' && editingServer.value) {
            await updateServer.mutateAsync({
                serverId: editingServer.value.id,
                payload,
            })
        } else {
            await createServer.mutateAsync(payload)
        }
        closeModal()
    } catch (err) {
        actionError.value = err instanceof Error ? err.message : 'Failed to save MCP server'
    }
}

async function toggleConnection(server: ProjectMcpServer) {
    actionError.value = ''
    try {
        await updateServer.mutateAsync({
            serverId: server.id,
            payload: { enabled: !server.effective_enabled },
        })
    } catch (err) {
        actionError.value = err instanceof Error ? err.message : 'Failed to update MCP server'
    }
}

async function resetToGlobal(server: ProjectMcpServer) {
    actionError.value = ''
    try {
        await deleteServer.mutateAsync(server.id)
    } catch (err) {
        actionError.value = err instanceof Error ? err.message : 'Failed to reset MCP server'
    }
}

async function deleteProjectServer(server: ProjectMcpServer) {
    actionError.value = ''
    openMenuId.value = null
    try {
        await deleteServer.mutateAsync(server.id)
    } catch (err) {
        actionError.value = err instanceof Error ? err.message : 'Failed to delete MCP server'
    }
}
</script>

<template>
    <div
        v-if="!project"
        data-testid="project-mcp-no-project"
        class="flex-1 flex items-center justify-center text-[#6B6A66] text-[13px]"
    >
        Select a project to manage its MCP servers.
    </div>

    <div
        v-else
        class="flex-1 min-w-0 overflow-auto px-9 pt-[26px] pb-[30px]"
        data-testid="project-mcp-section"
    >
        <div class="max-w-[820px] flex flex-col">
            <div class="flex flex-col gap-1 pb-2.5">
                <h2 class="m-0 text-[20px] font-bold tracking-[-0.01em] text-[#1F1F1E]">
                    MCP servers
                </h2>
                <span class="text-[13px] text-[#6B6A66]">
                    Connect the servers agents in this project can use, or add one just for this project.
                </span>
            </div>

            <p v-if="actionError && !modalOpen" class="mt-2 mb-0 text-[12.5px] text-[#B42318]">
                {{ actionError }}
            </p>

            <div v-if="isLoading" class="py-4 text-[13px] text-[#9A9893]">Loading…</div>

            <div
                v-else-if="servers.length === 0"
                data-testid="project-mcp-empty"
                class="mt-2.5 border border-dashed border-[#D6D4CE] rounded-xl py-8 px-6 text-center text-[13px] text-[#6B6A66]"
            >
                No MCP servers available yet. Add one for this project or configure global servers in All projects.
            </div>

            <div v-else class="flex flex-col pt-2.5">
                <div
                    v-for="server in servers"
                    :key="server.id"
                    :data-testid="`project-mcp-row-${server.name}`"
                    class="flex items-center gap-3.5 py-3.5 border-b border-[#F0EEEA]"
                >
                    <span
                        class="flex-none w-8 h-8 rounded-lg inline-flex items-center justify-center bg-[#F2F1EE] text-[#3D3C39] text-[13px] font-bold"
                    >
                        {{ server.name.slice(0, 1).toUpperCase() }}
                    </span>

                    <div class="flex-1 min-w-0 flex flex-col gap-[3px]">
                        <div class="flex items-center gap-2 flex-wrap">
                            <span class="text-[13.5px] font-semibold font-mono text-[#1F1F1E]">
                                {{ server.name }}
                            </span>
                            <span
                                :class="[
                                    'text-[11px] px-1.5 py-[1px] rounded-[5px]',
                                    server.scope === 'project'
                                        ? 'bg-[#FFF4D1] text-[#6B4E00]'
                                        : 'bg-[#F2F1EE] text-[#6B6A66]',
                                ]"
                            >
                                {{ server.scope === 'project' ? 'This project only' : 'From All projects' }}
                            </span>
                            <button
                                v-if="server.scope === 'global' && server.has_override"
                                type="button"
                                :data-testid="`project-mcp-reset-${server.name}`"
                                class="p-0 border-0 bg-transparent text-[11.5px] text-[#6B6A66] underline underline-offset-2 hover:text-[#1F1F1E] cursor-pointer"
                                @click="resetToGlobal(server)"
                            >
                                Reset to global
                            </button>
                        </div>

                        <span class="text-[12px] text-[#6B6A66] font-mono truncate">
                            {{ formatMcpCommand(server) }}
                        </span>
                    </div>

                    <span class="flex-none inline-flex items-center gap-1.5 w-[110px] text-[12px] text-[#6B6A66]">
                        <span
                            :class="[
                                'w-[7px] h-[7px] rounded-full',
                                server.effective_enabled ? 'bg-[#237A2F]' : 'bg-[#B5B3AD]',
                            ]"
                        />
                        {{ server.effective_enabled ? 'Connected' : 'Disconnected' }}
                    </span>

                    <button
                        type="button"
                        :data-testid="`project-mcp-toggle-${server.name}`"
                        :class="[
                            'flex-none w-[96px] h-[30px] rounded-[7px] text-[12.5px] cursor-pointer transition-colors',
                            server.effective_enabled
                                ? 'border border-[#E2E0DA] bg-white text-[#3D3C39] hover:bg-[#F7F6F3]'
                                : 'border-0 bg-[#1F1F1E] text-white hover:bg-[#323230]',
                        ]"
                        @click="toggleConnection(server)"
                    >
                        {{ server.effective_enabled ? 'Disconnect' : 'Connect' }}
                    </button>

                    <div v-if="server.scope === 'project'" class="relative flex-none" data-project-mcp-menu>
                        <button
                            type="button"
                            :aria-label="`More for ${server.name}`"
                            :data-testid="`project-mcp-more-${server.name}`"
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
                                @click="deleteProjectServer(server)"
                            >
                                Delete
                            </button>
                        </div>
                    </div>
                </div>
            </div>

            <button
                type="button"
                data-testid="add-project-mcp-btn"
                class="self-start mt-3.5 h-8 px-3 border border-dashed border-[#D6D4CE] rounded-lg bg-transparent text-[#3D3C39] text-[13px] cursor-pointer hover:border-[#1F1F1E]"
                @click="openCreateModal"
            >
                + Add server for this project
            </button>
        </div>

        <McpServerFormModal
            :open="modalOpen"
            :mode="modalMode"
            scope="project"
            :initial="editingServer"
            :submitting="createServer.isLoading.value || updateServer.isLoading.value"
            :error="actionError"
            @close="closeModal"
            @submit="handleSubmit"
        />
    </div>
</template>
