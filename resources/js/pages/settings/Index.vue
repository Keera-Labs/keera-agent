<script setup lang="ts">
import { Head } from '@inertiajs/vue3'
import { onMounted } from 'vue'
import { useAppLayoutStore } from '@/stores/appLayoutStore'

const layout = useAppLayoutStore()

onMounted(() => {
    const params = new URLSearchParams(window.location.search)
    const section = params.get('section') ?? undefined
    const project = params.get('project')
    layout.openSettings(section, project)
})
</script>

<template>
    <Head title="Settings" />
    <div class="flex-1 bg-surface" />
</template>
