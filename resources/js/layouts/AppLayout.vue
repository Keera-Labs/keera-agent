<script setup lang="ts">
import '@xterm/xterm/css/xterm.css'
import { storeToRefs } from 'pinia'
import { defineAsyncComponent, ref, watch } from 'vue'
import ResizeHandle from '@/components/ui/ResizeHandle.vue'
import { useResizablePanel } from '@/composables/useResizablePanel'
import { useSidebarSocket } from '@/composables/useSidebarSocket'
import AppHeader from '@/layouts/app/AppHeader.vue'
import StatusBar from '@/layouts/app/StatusBar.vue'
import ModalLayer from '@/layouts/ModalLayer.vue'
import ToastHost from '@/components/ToastHost.vue'
import RightPanel from '@/layouts/right-panel/RightPanel.vue'
import Sidebar from '@/layouts/sidebar/Sidebar.vue'
import { useAppLayoutStore } from '@/stores/appLayoutStore'
import { useDiffStore } from '@/stores/diffStore'
import { useEditorStore } from '@/stores/editorStore'

useSidebarSocket()
const layout = useAppLayoutStore()
const { sidebarOpen, rightPanelOpen, statusBarOpen } = storeToRefs(layout)
const { activeTab: activeEditorTab } = storeToRefs(useEditorStore())
const { activeTab: activeDiffTab } = storeToRefs(useDiffStore())

// Terminals refit themselves: their ResizeObserver fires as the main area changes width.
const sidebar = useResizablePanel({ storageKey: 'keera.layout.sidebarWidth', defaultWidth: 260, side: 'left' })
const rightPanel = useResizablePanel({ storageKey: 'keera.layout.rightPanelWidth', defaultWidth: 380, minWidth: 320, side: 'right' })

// Loaded with the first opened file or diff (Monaco is its own large chunk), then
// kept mounted so switching back to a tab does not rebuild the editor.
const EditorPane = defineAsyncComponent(() => import('@/layouts/editor/EditorPane.vue'))
const editorMounted = ref(false)
watch(activeEditorTab, tab => { if (tab) editorMounted.value = true })
const DiffPane = defineAsyncComponent(() => import('@/layouts/editor/DiffPane.vue'))
const diffMounted = ref(false)
watch(activeDiffTab, tab => { if (tab) diffMounted.value = true })

// Receives template refs as Element | ComponentPublicInstance; the holder is always a plain div.
function setHolder(el: unknown) {
    layout.setTerminalHolder(el as HTMLElement | null)
}
</script>

<!--
    Persistent Inertia layout: it never unmounts across navigations, so the
    terminal sessions owned by the app layout store survive page changes.
    Regions: a full-height left sidebar and right panel (the active project's
    changes, files, command output and commands), a center column with the header above the main area (page
    content, or the file editor above it while a file tab is active), and a
    bottom status bar.
-->
<template>
    <div class="flex flex-col w-full h-screen overflow-hidden bg-canvas">
        <div class="flex flex-1 overflow-hidden">
            <Sidebar v-show="sidebarOpen" id="app-sidebar" :style="{ width: `${sidebar.width.value}px` }" />
            <ResizeHandle v-show="sidebarOpen" :panel="sidebar" label="Resize sidebar" />

            <div class="flex-1 min-w-0 flex flex-col overflow-hidden">
                <AppHeader />

                <main class="relative flex-1 flex overflow-hidden bg-white">
                    <slot />
                    <!-- Overlays the page instead of hiding it, so terminals below keep their size. -->
                    <EditorPane v-if="editorMounted" v-show="activeEditorTab" />
                    <DiffPane v-if="diffMounted" v-show="activeDiffTab" />
                </main>
            </div>

            <ResizeHandle v-show="rightPanelOpen" :panel="rightPanel" label="Resize right panel" />
            <aside
                v-show="rightPanelOpen"
                id="app-right-panel"
                :style="{ width: `${rightPanel.width.value}px` }"
                class="shrink-0 bg-white border-l border-stroke flex flex-col overflow-hidden"
            >
                <RightPanel />
            </aside>
        </div>

        <footer v-show="statusBarOpen" id="app-status-bar" class="shrink-0">
            <StatusBar />
        </footer>

        <ModalLayer />
        <ToastHost />

        <!-- Off-screen parking spot for live xterm instances not shown in any slot. -->
        <div
            :ref="setHolder"
            data-terminal-holder
            aria-hidden="true"
            class="absolute left-[-99999px] top-0 w-[900px] h-[600px] overflow-hidden pointer-events-none"
        />
    </div>
</template>
