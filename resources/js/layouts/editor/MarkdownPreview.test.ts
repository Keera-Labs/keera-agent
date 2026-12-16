// @vitest-environment jsdom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia, type Pinia } from 'pinia'
import { nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { DEFAULT_EDITOR_SETTINGS, useEditorSettingsStore } from '@/stores/editorSettingsStore'
import { clearMermaidCache } from '@/editor/mermaid'
import MarkdownPreview from './MarkdownPreview.vue'

const mermaidMock = vi.hoisted(() => ({
    initialize: vi.fn(),
    render: vi.fn(),
}))

const monacoMock = vi.hoisted(() => ({
    loadMonaco: vi.fn(),
    colorizeElement: vi.fn(),
}))

vi.mock('mermaid', () => ({
    default: mermaidMock,
}))

vi.mock('@/editor/monaco', () => ({
    EDITOR_THEME: 'github-light',
    loadMonaco: monacoMock.loadMonaco,
}))

describe('MarkdownPreview mermaid support', () => {
    let pinia: Pinia

    beforeEach(() => {
        pinia = createPinia()
        setActivePinia(pinia)
        clearMermaidCache()
        mermaidMock.initialize.mockReset()
        mermaidMock.render.mockReset()
        monacoMock.loadMonaco.mockReset()
        monacoMock.colorizeElement.mockReset()

        mermaidMock.render.mockImplementation(async (id: string, source: string) => {
            if (source.includes('INVALID')) throw new Error('Syntax error in text')
            return {
                svg: `<svg id="${id}" data-source="${source.replaceAll('"', '')}"><text>${source}</text></svg>`,
            }
        })

        monacoMock.loadMonaco.mockResolvedValue({
            languages: {
                getLanguages: () => [{ id: 'typescript', aliases: ['TypeScript'], extensions: ['.ts'] }],
            },
            editor: {
                colorizeElement: monacoMock.colorizeElement.mockResolvedValue(undefined),
            },
        })
    })

    afterEach(() => {
        document.body.innerHTML = ''
    })

    it('renders fenced mermaid blocks including nested lists and blockquotes while leaving other code blocks unchanged', async () => {
        const source = [
            '# Architecture',
            '',
            '```mermaid',
            'graph TD',
            '  A --> B',
            '```',
            '',
            '- Item with nested diagram:',
            '',
            '  ```mermaid',
            '  sequenceDiagram',
            '    Alice->>Bob: Hello',
            '  ```',
            '',
            '> Quoted diagram:',
            '> ```mermaid',
            '> classDiagram',
            '>   Animal <|-- Duck',
            '> ```',
            '',
            '```ts',
            'const value = 42',
            '```',
        ].join('\n')

        const wrapper = mount(MarkdownPreview, { props: { source }, global: { plugins: [pinia] } })
        await flushPromises()
        await nextTick()

        const diagrams = wrapper.findAll('[data-testid="mermaid-diagram"]')
        expect(diagrams).toHaveLength(3)
        expect(wrapper.find('li [data-testid="mermaid-diagram"]').exists()).toBe(true)
        expect(wrapper.find('blockquote [data-testid="mermaid-diagram"]').exists()).toBe(true)
        expect(wrapper.findAll('[data-testid="mermaid-svg-host"] svg')).toHaveLength(3)

        const tsCode = wrapper.find('pre > code.language-ts')
        expect(tsCode.exists()).toBe(true)
        expect(tsCode.text()).toContain('const value = 42')
        expect(monacoMock.colorizeElement).toHaveBeenCalledTimes(1)
    })

    it('does not load mermaid when markdown has no mermaid blocks', async () => {
        const wrapper = mount(MarkdownPreview, {
            props: { source: '# Plain\n\n```ts\nconst x = 1\n```' },
            global: { plugins: [pinia] },
        })
        await flushPromises()

        expect(mermaidMock.render).not.toHaveBeenCalled()
        expect(wrapper.find('[data-testid="mermaid-diagram"]').exists()).toBe(false)
    })

    it('refuses diagrams that carry script markup and shows the source as inert text', async () => {
        const source = '```mermaid\nINVALID <script>alert(1)</script>\n```'
        const wrapper = mount(MarkdownPreview, { props: { source }, global: { plugins: [pinia] } })
        await flushPromises()
        await nextTick()

        const banner = wrapper.find('[data-testid="mermaid-error"]').text()
        expect(banner).toContain('Diagram blocked: it references external resources or unsafe markup.')
        expect(banner).not.toContain('syntax error')
        const fallback = wrapper.find('[data-testid="mermaid-error-fallback"]')
        expect(fallback.find('pre code').text()).toContain('INVALID <script>alert(1)</script>')
        expect(fallback.find('script').exists()).toBe(false)
    })

    it('shows the original source and a readable error when diagram syntax is invalid', async () => {
        const source = '```mermaid\nINVALID & syntax\n```'
        const wrapper = mount(MarkdownPreview, { props: { source }, global: { plugins: [pinia] } })
        await flushPromises()
        await nextTick()

        expect(wrapper.find('[data-testid="mermaid-error"]').text()).toContain('Syntax error in text')
        const fallback = wrapper.find('[data-testid="mermaid-error-fallback"]')
        expect(fallback.find('pre code').text()).toContain('INVALID & syntax')
        expect(fallback.find('script').exists()).toBe(false)
    })

    it('re-renders diagrams when editor theme changes between light and dark', async () => {
        const settings = useEditorSettingsStore()
        settings.saved = { ...DEFAULT_EDITOR_SETTINGS, theme: 'light' }

        const wrapper = mount(MarkdownPreview, {
            props: { source: '```mermaid\ngraph LR\n  A --> B\n```' },
            global: { plugins: [pinia] },
        })
        await flushPromises()

        expect(wrapper.find('[data-testid="markdown-preview"]').attributes('data-theme')).toBe('light')
        expect(mermaidMock.initialize).toHaveBeenLastCalledWith(expect.objectContaining({
            securityLevel: 'strict',
            theme: 'default',
        }))

        settings.saved = { ...DEFAULT_EDITOR_SETTINGS, theme: 'dark' }
        await flushPromises()
        await nextTick()

        expect(wrapper.find('[data-testid="markdown-preview"]').attributes('data-theme')).toBe('dark')
        expect(mermaidMock.initialize).toHaveBeenLastCalledWith(expect.objectContaining({
            securityLevel: 'strict',
            theme: 'dark',
        }))
        expect(mermaidMock.render).toHaveBeenCalledTimes(2)
    })

    it('only re-renders changed diagram blocks on live content updates', async () => {
        const wrapper = mount(MarkdownPreview, {
            props: {
                source: [
                    'Intro',
                    '',
                    '```mermaid',
                    'graph TD\n  A --> B',
                    '```',
                    '',
                    '```mermaid',
                    'graph TD\n  C --> D',
                    '```',
                ].join('\n'),
            },
            global: { plugins: [pinia] },
        })
        await flushPromises()
        expect(mermaidMock.render).toHaveBeenCalledTimes(2)

        await wrapper.setProps({
            source: [
                'Updated intro paragraph',
                '',
                '```mermaid',
                'graph TD\n  A --> B',
                '```',
                '',
                '```mermaid',
                'graph TD\n  C --> E',
                '```',
            ].join('\n'),
        })
        await flushPromises()

        expect(mermaidMock.render).toHaveBeenCalledTimes(3)
        expect(mermaidMock.render.mock.calls[2][1]).toBe('graph TD\n  C --> E')
    })

    it('supports toggling between diagram and source, copying source, and enlarging in a lightbox', async () => {
        const writeText = vi.fn().mockResolvedValue(undefined)
        Object.defineProperty(navigator, 'clipboard', {
            value: { writeText },
            configurable: true,
        })

        const wrapper = mount(MarkdownPreview, {
            props: { source: '```mermaid\ngraph TD\n  A --> B\n```' },
            attachTo: document.body,
            global: { plugins: [pinia] },
        })
        await flushPromises()
        await nextTick()

        await wrapper.find('[data-testid="mermaid-mode-source"]').trigger('click')
        expect(wrapper.find('[data-testid="mermaid-source"]').text()).toBe('graph TD\n  A --> B')

        await wrapper.find('[data-testid="mermaid-mode-diagram"]').trigger('click')
        await nextTick()
        expect(wrapper.find('[data-testid="mermaid-svg-host"] svg').exists()).toBe(true)

        await wrapper.find('[data-testid="mermaid-copy"]').trigger('click')
        await flushPromises()
        expect(writeText).toHaveBeenCalledWith('graph TD\n  A --> B')

        await wrapper.find('[data-testid="mermaid-expand"]').trigger('click')
        await nextTick()
        const lightbox = document.body.querySelector('[data-testid="mermaid-lightbox"]')
        expect(lightbox).not.toBeNull()
        expect(lightbox?.querySelector('svg')).not.toBeNull()

        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
        await nextTick()
        expect(document.body.querySelector('[data-testid="mermaid-lightbox"]')).toBeNull()

        wrapper.unmount()
    })
})
