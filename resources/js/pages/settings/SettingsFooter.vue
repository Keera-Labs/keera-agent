<script setup lang="ts">
import { storeToRefs } from 'pinia'
import { computed } from 'vue'
import { useSettingsFormStore } from '@/stores/settingsFormStore'

defineProps<{
    confirmingClose?: boolean
}>()

const emit = defineEmits<{
    keepEditing: []
    discardAndClose: []
    saveAndClose: []
}>()

const formStore = useSettingsFormStore()
const { dirty, saveState, error } = storeToRefs(formStore)

const statusText = computed(() => {
    if (saveState.value === 'saving') return 'Saving…'
    if (saveState.value === 'error') return error.value || 'Could not save changes'
    if (dirty.value) return 'Unsaved changes'
    return '✓ All changes saved'
})
</script>

<template>
    <footer
        data-testid="settings-footer"
        class="shrink-0 h-[60px] flex items-center gap-2.5 px-6 border-t border-[#EEECE7] bg-white"
    >
        <template v-if="confirmingClose && dirty">
            <span
                data-testid="settings-unsaved-warning"
                class="text-[12.5px] font-medium text-[#8A4A0A]"
            >
                You have unsaved changes. Save or discard before closing?
            </span>
            <span class="flex-1" />
            <button
                type="button"
                data-testid="settings-keep-editing"
                class="h-9 px-3.5 border border-[#DEDCD6] rounded-[8px] bg-white text-[#3D3C39] text-[13px] cursor-pointer hover:bg-[#FAFAF8]"
                @click="emit('keepEditing')"
            >
                Keep editing
            </button>
            <button
                type="button"
                data-testid="settings-discard-close"
                :disabled="saveState === 'saving'"
                class="h-9 px-3.5 border border-[#E5C5C3] rounded-[8px] bg-[#FEF3F2] text-[#B42318] text-[13px] font-medium cursor-pointer hover:bg-[#FEE4E2] disabled:opacity-45"
                @click="emit('discardAndClose')"
            >
                Discard &amp; close
            </button>
            <button
                type="button"
                data-testid="settings-save-close"
                :disabled="saveState === 'saving'"
                class="h-9 px-[18px] border-0 rounded-[8px] bg-[#1F1F1E] text-white text-[13px] font-semibold cursor-pointer hover:opacity-90 disabled:opacity-45"
                @click="emit('saveAndClose')"
            >
                Save &amp; close
            </button>
        </template>

        <template v-else>
            <span
                data-testid="settings-footer-status"
                :class="[
                    'text-[12.5px]',
                    saveState === 'error' ? 'text-[#B42318]' : 'text-[#6B6A66]',
                ]"
            >
                {{ statusText }}
            </span>
            <span class="flex-1" />
            <button
                type="button"
                data-testid="settings-footer-discard"
                :disabled="!dirty || saveState === 'saving'"
                class="h-9 px-3.5 border border-[#DEDCD6] rounded-[8px] bg-white text-[#3D3C39] text-[13px] cursor-pointer hover:bg-[#FAFAF8] disabled:opacity-45 disabled:cursor-default"
                @click="formStore.discardAll()"
            >
                Discard
            </button>
            <button
                type="button"
                data-testid="settings-footer-save"
                :disabled="!dirty || saveState === 'saving'"
                class="h-9 px-[18px] border-0 rounded-[8px] bg-[#1F1F1E] text-white text-[13px] font-semibold cursor-pointer hover:opacity-90 disabled:opacity-45 disabled:cursor-default"
                @click="formStore.saveAll()"
            >
                Save
            </button>
        </template>
    </footer>
</template>
