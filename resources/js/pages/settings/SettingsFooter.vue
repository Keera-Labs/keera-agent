<script setup lang="ts">
import { storeToRefs } from 'pinia'
import { computed } from 'vue'
import { useSettingsFormStore } from '@/stores/settingsFormStore'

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
    </footer>
</template>
