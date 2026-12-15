<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Icon from '@/components/ui/Icon.vue'
import {
    getCachedMermaid,
    mountSanitizedSvg,
    renderMermaidDiagram,
    type MermaidTheme,
} from '@/editor/mermaid'

const props = defineProps<{
    source: string
    theme: MermaidTheme
}>()

const mode = ref<'diagram' | 'source'>('diagram')
const svg = ref<string | null>(null)
const error = ref<string | null>(null)
const blocked = ref(false)
const loading = ref(false)
const copied = ref(false)
const enlarged = ref(false)

const svgHost = ref<HTMLElement | null>(null)
const modalSvgHost = ref<HTMLElement | null>(null)

let mounted = false
let renderToken = 0
let copyResetTimer: ReturnType<typeof setTimeout> | null = null

async function renderDiagram() {
    if (!mounted || typeof window === 'undefined') return
    const trimmed = props.source.trim()
    if (!trimmed) {
        svg.value = null
        error.value = 'Empty Mermaid diagram'
        blocked.value = false
        loading.value = false
        return
    }

    const cached = getCachedMermaid(trimmed, props.theme)
    if (cached) {
        loading.value = false
        if (cached.ok) {
            svg.value = cached.svg
            error.value = null
        } else {
            svg.value = null
            error.value = cached.error
            blocked.value = cached.blocked === true
        }
        return
    }

    const token = ++renderToken
    loading.value = !svg.value
    const result = await renderMermaidDiagram(trimmed, props.theme)
    if (!mounted || token !== renderToken) return

    loading.value = false
    if (result.ok) {
        svg.value = result.svg
        error.value = null
    } else {
        svg.value = null
        error.value = result.error
        blocked.value = result.blocked === true
    }
}

async function copySource() {
    if (typeof navigator === 'undefined' || !navigator.clipboard) return
    try {
        await navigator.clipboard.writeText(props.source)
        copied.value = true
        if (copyResetTimer) clearTimeout(copyResetTimer)
        copyResetTimer = setTimeout(() => { copied.value = false }, 1500)
    } catch {
        copied.value = false
    }
}

function openEnlarged() {
    if (!svg.value) return
    enlarged.value = true
}

function closeEnlarged() {
    enlarged.value = false
}

function onWindowKeydown(event: KeyboardEvent) {
    if (event.key === 'Escape') closeEnlarged()
}

watch(enlarged, open => {
    if (typeof window === 'undefined') return
    if (open) window.addEventListener('keydown', onWindowKeydown)
    else window.removeEventListener('keydown', onWindowKeydown)
})

watch([svg, mode, svgHost], ([nextSvg, nextMode, host]) => {
    if (!host || nextMode !== 'diagram') return
    if (nextSvg) mountSanitizedSvg(host, nextSvg)
    else host.replaceChildren()
}, { flush: 'post' })

watch([enlarged, svg, modalSvgHost], ([isOpen, nextSvg, host]) => {
    if (!isOpen || !host || !nextSvg) return
    mountSanitizedSvg(host, nextSvg)
}, { flush: 'post' })

watch([() => props.source, () => props.theme], () => {
    renderDiagram()
})

onMounted(() => {
    mounted = true
    renderDiagram()
})

onBeforeUnmount(() => {
    mounted = false
    if (copyResetTimer) clearTimeout(copyResetTimer)
    if (typeof window !== 'undefined') window.removeEventListener('keydown', onWindowKeydown)
})
</script>

<template>
    <div
        class="mermaid-card"
        :data-theme="props.theme"
        data-testid="mermaid-diagram"
    >
        <div class="mermaid-toolbar">
            <span class="mermaid-label">Mermaid</span>
            <div class="mermaid-actions">
                <div
                    v-if="!error"
                    class="mermaid-mode-toggle"
                    role="group"
                    aria-label="Diagram view mode"
                >
                    <button
                        type="button"
                        class="mermaid-btn"
                        :class="{ 'is-active': mode === 'diagram' }"
                        :aria-pressed="mode === 'diagram'"
                        data-testid="mermaid-mode-diagram"
                        @click="mode = 'diagram'"
                    >
                        Diagram
                    </button>
                    <button
                        type="button"
                        class="mermaid-btn"
                        :class="{ 'is-active': mode === 'source' }"
                        :aria-pressed="mode === 'source'"
                        data-testid="mermaid-mode-source"
                        @click="mode = 'source'"
                    >
                        Source
                    </button>
                </div>

                <button
                    type="button"
                    class="mermaid-btn"
                    :aria-label="copied ? 'Copied source' : 'Copy Mermaid source'"
                    data-testid="mermaid-copy"
                    @click="copySource"
                >
                    <Icon :name="copied ? 'check' : 'copy'" :size="12" />
                    <span>{{ copied ? 'Copied' : 'Copy' }}</span>
                </button>

                <button
                    v-if="svg && !error"
                    type="button"
                    class="mermaid-btn"
                    aria-label="Enlarge diagram"
                    data-testid="mermaid-expand"
                    @click="openEnlarged"
                >
                    <Icon name="maximize-2" :size="12" />
                </button>
            </div>
        </div>

        <div v-if="error" class="mermaid-error-block" data-testid="mermaid-error-fallback">
            <div class="mermaid-error-banner" role="alert" data-testid="mermaid-error">
                <Icon name="info" :size="13" class="shrink-0" />
                <span>{{ blocked ? error : `Mermaid syntax error: ${error}` }}</span>
            </div>
            <pre class="mermaid-source"><code>{{ props.source }}</code></pre>
        </div>

        <pre
            v-else-if="mode === 'source'"
            class="mermaid-source"
            data-testid="mermaid-source"
        ><code>{{ props.source }}</code></pre>

        <div v-else class="mermaid-viewport" data-testid="mermaid-viewport">
            <div v-if="loading" class="mermaid-loading" data-testid="mermaid-loading">
                Rendering diagram…
            </div>
            <div
                ref="svgHost"
                class="mermaid-canvas"
                :class="{ 'is-clickable': !!svg }"
                :role="svg ? 'button' : undefined"
                :tabindex="svg ? 0 : undefined"
                :aria-label="svg ? 'Click to enlarge diagram' : undefined"
                data-testid="mermaid-svg-host"
                @click="openEnlarged"
                @keydown.enter.prevent="openEnlarged"
                @keydown.space.prevent="openEnlarged"
            />
        </div>

        <Teleport to="body">
            <div
                v-if="enlarged"
                class="mermaid-lightbox-backdrop"
                :class="{ 'is-dark': props.theme === 'dark' }"
                role="dialog"
                aria-modal="true"
                aria-label="Enlarged Mermaid diagram"
                data-testid="mermaid-lightbox"
                @click.self="closeEnlarged"
            >
                <div class="mermaid-lightbox-panel">
                    <div class="mermaid-lightbox-header">
                        <span class="mermaid-label">Mermaid Diagram</span>
                        <button
                            type="button"
                            class="mermaid-btn"
                            aria-label="Close enlarged diagram"
                            data-testid="mermaid-lightbox-close"
                            @click="closeEnlarged"
                        >
                            <Icon name="x" :size="14" />
                            <span>Close</span>
                        </button>
                    </div>
                    <div class="mermaid-lightbox-body">
                        <div ref="modalSvgHost" class="mermaid-lightbox-svg" />
                    </div>
                </div>
            </div>
        </Teleport>
    </div>
</template>

<style scoped>
.mermaid-card {
    margin: 0 0 1em;
    border: 1px solid var(--md-border, #d1d9e0);
    border-radius: 8px;
    background: var(--md-subtle, #f6f8fa);
    overflow: hidden;
}

.mermaid-toolbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
    padding: 0.4rem 0.75rem;
    border-bottom: 1px solid var(--md-border, #d1d9e0);
    font-size: 0.75rem;
    color: var(--md-muted, #59636e);
}

.mermaid-label {
    font-weight: 600;
    letter-spacing: 0.02em;
    user-select: none;
}

.mermaid-actions {
    display: flex;
    align-items: center;
    gap: 0.375rem;
}

.mermaid-mode-toggle {
    display: inline-flex;
    align-items: center;
    border: 1px solid var(--md-border, #d1d9e0);
    border-radius: 6px;
    overflow: hidden;
}

.mermaid-mode-toggle .mermaid-btn {
    border: 0;
    border-radius: 0;
}

.mermaid-btn {
    display: inline-flex;
    align-items: center;
    gap: 0.25rem;
    height: 1.5rem;
    padding: 0 0.5rem;
    border: 1px solid var(--md-border, #d1d9e0);
    border-radius: 6px;
    background: transparent;
    color: var(--md-muted, #59636e);
    font-size: 0.75rem;
    line-height: 1;
    cursor: pointer;
    transition: background-color 120ms ease, color 120ms ease;
}

.mermaid-btn:hover {
    color: var(--md-text, #1f2328);
    background: rgba(128, 128, 128, 0.12);
}

.mermaid-btn.is-active {
    color: var(--md-text, #1f2328);
    background: rgba(128, 128, 128, 0.18);
    font-weight: 600;
}

.mermaid-viewport {
    padding: 1rem;
    overflow-x: auto;
    background: var(--md-diagram-bg, #ffffff);
}

.mermaid-card[data-theme="dark"] .mermaid-viewport {
    background: #0d1117;
}

.mermaid-loading {
    padding: 1rem 0;
    text-align: center;
    font-size: 0.8rem;
    color: var(--md-muted, #59636e);
}

.mermaid-canvas {
    display: flex;
    justify-content: safe center;
    min-width: 0;
}

.mermaid-canvas.is-clickable {
    cursor: zoom-in;
}

.mermaid-canvas :deep(svg) {
    max-width: none;
    height: auto;
    flex: 0 0 auto;
    display: block;
}

.mermaid-error-banner {
    display: flex;
    align-items: flex-start;
    gap: 0.5rem;
    padding: 0.6rem 0.85rem;
    border-bottom: 1px solid var(--md-border, #d1d9e0);
    background: rgba(207, 34, 46, 0.08);
    color: #cf222e;
    font-size: 0.8rem;
    line-height: 1.4;
}

.mermaid-card[data-theme="dark"] .mermaid-error-banner {
    background: rgba(248, 81, 73, 0.14);
    color: #ff7b72;
}

.mermaid-source {
    margin: 0 !important;
    padding: 0.85rem 1rem !important;
    border-radius: 0 !important;
    overflow-x: auto;
    font-family: var(--font-mono);
    font-size: 85%;
    line-height: 1.45;
    background: transparent !important;
}

.mermaid-source > code {
    padding: 0;
    background: transparent;
    white-space: pre;
}

.mermaid-lightbox-backdrop {
    position: fixed;
    inset: 0;
    z-index: 60;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 1.5rem;
    background: rgba(0, 0, 0, 0.65);
}

.mermaid-lightbox-panel {
    display: flex;
    flex-direction: column;
    width: min(92vw, 1280px);
    max-height: 90vh;
    border: 1px solid #d1d9e0;
    border-radius: 10px;
    background: #ffffff;
    color: #1f2328;
    overflow: hidden;
    box-shadow: 0 20px 60px rgba(0, 0, 0, 0.35);
}

.mermaid-lightbox-backdrop.is-dark .mermaid-lightbox-panel {
    border-color: #3d444d;
    background: #0d1117;
    color: #f0f6fc;
}

.mermaid-lightbox-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0.65rem 1rem;
    border-bottom: 1px solid #d1d9e0;
}

.mermaid-lightbox-backdrop.is-dark .mermaid-lightbox-header {
    border-bottom-color: #3d444d;
}

.mermaid-lightbox-body {
    flex: 1 1 auto;
    min-height: 0;
    overflow: auto;
    padding: 1.5rem;
}

.mermaid-lightbox-svg {
    display: flex;
    justify-content: safe center;
    min-width: max-content;
}

.mermaid-lightbox-svg :deep(svg) {
    max-width: none;
    height: auto;
    display: block;
}
</style>
