<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
    MCP_PROVIDERS,
    type McpProvider,
    type McpServer,
    type McpServerStorePayload,
    type McpTransport,
} from '@/queries/mcpServersQuery'

const props = defineProps<{
    open: boolean
    mode: 'create' | 'edit'
    scope: 'global' | 'project'
    initial?: McpServer | null
    submitting?: boolean
    error?: string
}>()

const emit = defineEmits<{
    close: []
    submit: [payload: McpServerStorePayload]
}>()

const name = ref('')
const transport = ref<McpTransport>('stdio')
const command = ref('')
const argsText = ref('')
const url = ref('')
const envText = ref('')
const initialEnvText = ref('')
const providers = ref<McpProvider[]>(['claude', 'codex', 'gemini'])
const validationError = ref('')

function hydrate() {
    validationError.value = ''
    if (props.mode === 'edit' && props.initial) {
        name.value = props.initial.name
        transport.value = props.initial.transport
        command.value = props.initial.command ?? ''
        argsText.value = (props.initial.args ?? []).join(' ')
        url.value = props.initial.url ?? ''
        envText.value = Object.entries(props.initial.env ?? {})
            .map(([key, val]) => `${key}=${val}`)
            .join('\n')
        initialEnvText.value = envText.value
        providers.value = [...(props.initial.providers ?? ['claude', 'codex', 'gemini'])]
        return
    }
    name.value = ''
    transport.value = 'stdio'
    command.value = ''
    argsText.value = ''
    url.value = ''
    envText.value = ''
    initialEnvText.value = ''
    providers.value = ['claude', 'codex', 'gemini']
}

watch(
    () => [props.open, props.initial, props.mode],
    () => {
        if (props.open) hydrate()
    },
    { immediate: true },
)

const title = computed(() => {
    if (props.mode === 'edit') return 'Edit MCP server'
    return props.scope === 'project' ? 'Add server for this project' : 'Add MCP server'
})

function toggleProvider(provider: McpProvider) {
    if (providers.value.includes(provider)) {
        providers.value = providers.value.filter(p => p !== provider)
    } else {
        providers.value = [...providers.value, provider]
    }
}

function parseEnv(raw: string): Record<string, string> {
    const result: Record<string, string> = {}
    for (const line of raw.split('\n')) {
        const trimmed = line.trim()
        if (!trimmed) continue
        const eq = trimmed.indexOf('=')
        if (eq <= 0) continue
        const key = trimmed.slice(0, eq).trim()
        const val = trimmed.slice(eq + 1).trim()
        if (key) result[key] = val
    }
    return result
}

function handleSubmit() {
    validationError.value = ''
    const trimmedName = name.value.trim()
    if (!trimmedName) {
        validationError.value = 'Server name is required.'
        return
    }
    if (transport.value === 'stdio' && !command.value.trim()) {
        validationError.value = 'Command is required for stdio servers.'
        return
    }
    if (transport.value === 'http' && !url.value.trim()) {
        validationError.value = 'URL is required for HTTP servers.'
        return
    }

    const args = argsText.value
        .trim()
        .split(/\s+/)
        .filter(Boolean)

    const payload: McpServerStorePayload = {
        name: trimmedName,
        transport: transport.value,
        command: transport.value === 'stdio' ? command.value.trim() : null,
        args: transport.value === 'stdio' ? args : [],
        url: transport.value === 'http' ? url.value.trim() : null,
        providers: providers.value,
        enabled: props.initial ? props.initial.enabled : true,
        source: props.initial ? props.initial.source : 'user',
    }
    if (props.mode !== 'edit' || envText.value !== initialEnvText.value) {
        payload.env = parseEnv(envText.value)
    }

    emit('submit', payload)
}
</script>

<template>
    <div
        v-if="open"
        class="fixed inset-0 z-[250] bg-black/35 flex items-center justify-center p-4"
        data-testid="mcp-server-modal-backdrop"
        @click.self="emit('close')"
    >
        <div
            role="dialog"
            aria-modal="true"
            :aria-label="title"
            data-testid="mcp-server-modal"
            class="w-full max-w-[480px] rounded-xl bg-white border border-[#E2E0DA] shadow-xl overflow-hidden text-[#1F1F1E]"
        >
            <div class="px-5 py-4 border-b border-[#F0EEEA] flex items-center justify-between">
                <h3 class="m-0 text-[15px] font-semibold">{{ title }}</h3>
                <button
                    type="button"
                    aria-label="Close"
                    class="w-7 h-7 rounded-md text-[#6B6A66] hover:bg-[#F2F1EE] cursor-pointer"
                    @click="emit('close')"
                >
                    ✕
                </button>
            </div>

            <form class="p-5 flex flex-col gap-4" @submit.prevent="handleSubmit">
                <div class="flex flex-col gap-1.5">
                    <label for="mcp-name" class="text-[12.5px] font-medium text-[#3D3C39]">Name</label>
                    <input
                        id="mcp-name"
                        v-model="name"
                        type="text"
                        placeholder="github"
                        class="h-9 px-3 rounded-lg border border-[#E2E0DA] text-[13px] font-mono focus:outline-none focus:border-[#1F1F1E]"
                    >
                </div>

                <div class="flex flex-col gap-1.5">
                    <span class="text-[12.5px] font-medium text-[#3D3C39]">Transport</span>
                    <div class="inline-flex self-start gap-1 p-0.5 rounded-lg bg-[#F2F1EE]">
                        <button
                            type="button"
                            :aria-pressed="transport === 'stdio'"
                            :class="[
                                'h-7 px-3 rounded-md text-[12.5px] cursor-pointer transition-colors',
                                transport === 'stdio'
                                    ? 'bg-white text-[#1F1F1E] font-medium shadow-xs'
                                    : 'text-[#6B6A66]',
                            ]"
                            @click="transport = 'stdio'"
                        >
                            stdio
                        </button>
                        <button
                            type="button"
                            :aria-pressed="transport === 'http'"
                            :class="[
                                'h-7 px-3 rounded-md text-[12.5px] cursor-pointer transition-colors',
                                transport === 'http'
                                    ? 'bg-white text-[#1F1F1E] font-medium shadow-xs'
                                    : 'text-[#6B6A66]',
                            ]"
                            @click="transport = 'http'"
                        >
                            http
                        </button>
                    </div>
                </div>

                <template v-if="transport === 'stdio'">
                    <div class="flex flex-col gap-1.5">
                        <label for="mcp-command" class="text-[12.5px] font-medium text-[#3D3C39]">Command</label>
                        <input
                            id="mcp-command"
                            v-model="command"
                            type="text"
                            placeholder="npx"
                            class="h-9 px-3 rounded-lg border border-[#E2E0DA] text-[13px] font-mono focus:outline-none focus:border-[#1F1F1E]"
                        >
                    </div>

                    <div class="flex flex-col gap-1.5">
                        <label for="mcp-args" class="text-[12.5px] font-medium text-[#3D3C39]">Arguments</label>
                        <input
                            id="mcp-args"
                            v-model="argsText"
                            type="text"
                            placeholder="-y @modelcontextprotocol/server-github"
                            class="h-9 px-3 rounded-lg border border-[#E2E0DA] text-[13px] font-mono focus:outline-none focus:border-[#1F1F1E]"
                        >
                    </div>
                </template>

                <div v-else class="flex flex-col gap-1.5">
                    <label for="mcp-url" class="text-[12.5px] font-medium text-[#3D3C39]">URL</label>
                    <input
                        id="mcp-url"
                        v-model="url"
                        type="url"
                        placeholder="https://example.com/mcp"
                        class="h-9 px-3 rounded-lg border border-[#E2E0DA] text-[13px] font-mono focus:outline-none focus:border-[#1F1F1E]"
                    >
                </div>

                <div class="flex flex-col gap-1.5">
                    <label for="mcp-env" class="text-[12.5px] font-medium text-[#3D3C39]">
                        Environment variables (KEY=VALUE, one per line)
                    </label>
                    <textarea
                        id="mcp-env"
                        v-model="envText"
                        rows="3"
                        placeholder="GITHUB_TOKEN=..."
                        class="p-2.5 rounded-lg border border-[#E2E0DA] text-[12.5px] font-mono focus:outline-none focus:border-[#1F1F1E]"
                    />
                    <span v-if="mode === 'edit'" class="text-[11.5px] text-[#6B6A66]">
                        Masked secret values are preserved unless replaced or removed.
                    </span>
                </div>

                <div class="flex flex-col gap-1.5">
                    <span class="text-[12.5px] font-medium text-[#3D3C39]">Used by</span>
                    <div class="flex items-center gap-1.5">
                        <button
                            v-for="pv in MCP_PROVIDERS"
                            :key="pv.id"
                            type="button"
                            :aria-pressed="providers.includes(pv.id)"
                            :class="[
                                'h-7 px-2.5 rounded-md text-[12px] cursor-pointer transition-colors',
                                providers.includes(pv.id)
                                    ? 'border border-[#1F1F1E] bg-[#1F1F1E] text-white'
                                    : 'border border-[#DEDCD6] bg-white text-[#6B6A66]',
                            ]"
                            @click="toggleProvider(pv.id)"
                        >
                            {{ pv.label }}
                        </button>
                    </div>
                </div>

                <p v-if="validationError || error" class="m-0 text-[12px] text-[#B42318]">
                    {{ validationError || error }}
                </p>

                <div class="flex items-center justify-end gap-2 pt-2 border-t border-[#F0EEEA]">
                    <button
                        type="button"
                        class="h-8 px-3 rounded-lg border border-[#E2E0DA] bg-white text-[#3D3C39] text-[13px] cursor-pointer"
                        @click="emit('close')"
                    >
                        Cancel
                    </button>
                    <button
                        type="submit"
                        :disabled="submitting"
                        class="h-8 px-3.5 rounded-lg bg-[#1F1F1E] text-white text-[13px] font-semibold cursor-pointer disabled:opacity-50"
                    >
                        {{ mode === 'edit' ? 'Save server' : 'Add server' }}
                    </button>
                </div>
            </form>
        </div>
    </div>
</template>
