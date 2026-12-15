<script setup lang="ts">
import AppearanceSection from '@/layouts/settings/AppearanceSection.vue'
import EditorSection from '@/layouts/settings/EditorSection.vue'
</script>

<template>
    <div class="flex-1 min-h-0 overflow-y-auto px-9 py-7" data-testid="legacy-editor-section">
        <div class="max-w-[720px] flex flex-col gap-8">
            <EditorSection />
            <div class="h-px bg-[#EEECE7]" />
            <AppearanceSection />
        </div>
    </div>
</template>
