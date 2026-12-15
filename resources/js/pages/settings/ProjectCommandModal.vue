<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import type { Command } from '@/components/commands/types'
import { vFocus } from '@/components/commands/vFocus'
import { useCommandCrud } from '@/composables/useCommandCrud'

const props = defineProps<{
    projectId: number
    command: Command | null
}>()

const emit = defineEmits<{
    close: []
}>()

const crud = useCommandCrud(() => props.projectId)

const name = ref(props.command?.label ?? '')
const script = ref(props.command?.command ?? '')
const attempted = ref(false)
const saving = ref(false)
const deleting = ref(false)
const error = ref('')

const isEditing = computed(() => props.command !== null)
const busy = computed(() => saving.value || deleting.value)
const nameMissing = computed(() => attempted.value && !name.value.trim())
const scriptMissing = computed(() => attempted.value && !script.value.trim())
const dialogTitle = computed(() => (isEditing.value ? 'Edit command' : 'New command'))
const saveLabel = computed(() => {
    if (saving.value) return 'Saving…'
    return isEditing.value ? 'Save' : 'Add command'
})

async function save() {
    attempted.value = true
    if (busy.value || !name.value.trim() || !script.value.trim()) return
    error.value = ''
    saving.value = true
    const trimmedName = name.value.trim()
    const trimmedScript = script.value.trim()
    const failure = props.command
        ? await crud.update(props.command, trimmedName, trimmedScript)
        : await crud.create(trimmedName, trimmedScript)
    saving.value = false
    if (failure) {
        error.value = failure
        return
    }
    emit('close')
}

async function handleDelete() {
    if (!props.command || busy.value) return
    error.value = ''
    deleting.value = true
    const failure = await crud.remove(props.command)
    deleting.value = false
    if (failure) {
        error.value = failure
        return
    }
    emit('close')
}

function requestClose() {
    if (busy.value) return
    emit('close')
}

function onFormKeydown(event: KeyboardEvent) {
    if (event.key !== 'Enter' || !(event.metaKey || event.ctrlKey)) return
    event.preventDefault()
    void save()
}

function onWindowKeydown(event: KeyboardEvent) {
    if (event.key !== 'Escape') return
    event.preventDefault()
    event.stopPropagation()
    requestClose()
}

onMounted(() => window.addEventListener('keydown', onWindowKeydown, { capture: true }))
onBeforeUnmount(() => window.removeEventListener('keydown', onWindowKeydown, { capture: true }))
</script>

<template>
    <div
        data-testid="project-command-modal-backdrop"
        class="absolute inset-0 z-20 flex items-center justify-center bg-[#1F1F1E]/[0.28] p-4"
        @click.self="requestClose"
    >
        <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="cmd-dlg-title"
            data-testid="project-command-modal"
            class="w-full max-w-[560px] flex flex-col gap-4 px-6 pt-[22px] pb-5 rounded-[14px] bg-white shadow-[0_20px_50px_rgba(20,20,19,0.22),0_0_0_1px_rgba(20,20,19,0.06)]"
        >
            <form class="flex flex-col gap-4" novalidate @submit.prevent="save" @keydown="onFormKeydown">
                <h3 id="cmd-dlg-title" class="m-0 text-[16px] font-bold text-[#1F1F1E]">
                    {{ dialogTitle }}
                </h3>

                <label class="flex flex-col gap-1.5 text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                    NAME
                    <input
                        v-model="name"
                        v-focus
                        type="text"
                        data-testid="project-command-name"
                        placeholder="e.g. Run tests"
                        :aria-invalid="nameMissing"
                        :class="[
                            'h-9 box-border px-2.5 border rounded-[8px] bg-white text-[#1F1F1E] text-[13.5px] font-normal tracking-normal outline-[#1F1F1E]',
                            nameMissing ? 'border-[#B42318]' : 'border-[#E2E0DA]',
                        ]"
                    >
                    <span v-if="nameMissing" data-testid="project-command-name-error" class="text-[12px] font-normal tracking-normal text-[#B42318]">
                        Name is required
                    </span>
                </label>

                <label class="flex flex-col gap-1.5 text-[12px] font-semibold tracking-[0.05em] text-[#6B6A66]">
                    COMMAND
                    <textarea
                        v-model="script"
                        data-testid="project-command-script"
                        rows="6"
                        spellcheck="false"
                        autocapitalize="off"
                        autocomplete="off"
                        placeholder="One command per line"
                        :aria-invalid="scriptMissing"
                        :class="[
                            'resize-y min-h-[120px] box-border px-3 py-2.5 border rounded-[8px] bg-[#FAFAF8] text-[#1F1F1E] font-mono text-[12.5px] font-normal tracking-normal leading-[1.6] outline-[#1F1F1E]',
                            scriptMissing ? 'border-[#B42318]' : 'border-[#E2E0DA]',
                        ]"
                    />
                    <span v-if="scriptMissing" data-testid="project-command-script-error" class="text-[12px] font-normal tracking-normal text-[#B42318]">
                        Command is required
                    </span>
                    <span class="text-[12px] font-normal tracking-normal text-[#9A9893]">
                        Each line runs in order from the agent’s worktree and stops at the first failure.
                    </span>
                </label>

                <p
                    v-if="error"
                    role="alert"
                    data-testid="project-command-error"
                    class="m-0 text-[12.5px] text-[#B42318] break-words"
                >
                    {{ error }}
                </p>

                <div class="flex items-center gap-2 pt-1">
                    <button
                        v-if="isEditing"
                        type="button"
                        data-testid="project-command-delete"
                        :disabled="busy"
                        class="h-[34px] px-2.5 inline-flex items-center gap-1.5 border-0 rounded-[8px] bg-transparent text-[#B42318] text-[13px] cursor-pointer hover:bg-[#FEF3F2] disabled:opacity-50"
                        @click="handleDelete"
                    >
                        <svg
                            width="15"
                            height="15"
                            viewBox="0 0 24 24"
                            fill="none"
                            stroke="currentColor"
                            stroke-width="1.8"
                            stroke-linecap="round"
                            stroke-linejoin="round"
                            aria-hidden="true"
                        >
                            <path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3" />
                        </svg>
                        {{ deleting ? 'Deleting…' : 'Delete' }}
                    </button>
                    <span class="flex-1" />
                    <button
                        type="button"
                        data-testid="project-command-cancel"
                        :disabled="busy"
                        class="h-[34px] px-3.5 border border-[#E2E0DA] rounded-[8px] bg-white text-[#1F1F1E] text-[13px] cursor-pointer hover:bg-[#FAFAF8] disabled:opacity-50"
                        @click="requestClose"
                    >
                        Cancel
                    </button>
                    <button
                        type="submit"
                        data-testid="project-command-save"
                        :disabled="busy"
                        class="h-[34px] px-4 border-0 rounded-[8px] bg-[#1F1F1E] text-white text-[13px] font-semibold cursor-pointer hover:opacity-90 disabled:opacity-50"
                    >
                        {{ saveLabel }}
                    </button>
                </div>
            </form>
        </div>
    </div>
</template>
