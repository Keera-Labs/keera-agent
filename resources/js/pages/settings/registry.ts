import type { Component } from 'vue'
import AiModelsSection from './AiModelsSection.vue'
import LegacyAgentsSection from './LegacyAgentsSection.vue'
import LegacyEditorSection from './LegacyEditorSection.vue'
import PluginsTab from './PluginsTab.vue'
import ProjectCommandsSection from './ProjectCommandsSection.vue'
import SettingsPlaceholder from './SettingsPlaceholder.vue'

export type SettingsScope = 'global' | 'project'

export interface SettingsSectionDefinition {
    id: string
    label: string
    group: string
    scope: SettingsScope
    iconPath: string
    component: Component
    placeholder?: boolean
    description?: string
    summaryKey?: string
}

export interface SettingsNavGroup {
    id: string
    label: string
    color: string
    scope: SettingsScope
    sections: SettingsSectionDefinition[]
}

const SECTION_ICONS: Record<string, string> = {
    models: 'M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z',
    agents: 'M4 5h16v11H8l-4 4zM8 9h8M8 12h5',
    mcp: 'M4 7h16M4 12h16M4 17h16M8 7v10M16 7v10',
    workflows: 'M5 6a2 2 0 1 0 0 .1M19 18a2 2 0 1 0 0 .1M7 6h6a4 4 0 0 1 4 4v6',
    workflow: 'M5 6a2 2 0 1 0 0 .1M19 18a2 2 0 1 0 0 .1M7 6h6a4 4 0 0 1 4 4v6',
    general: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1',
    editor: 'M8 7l-5 5 5 5M16 7l5 5-5 5',
    terminal: 'M4 5h16v14H4zM8 10l3 2-3 2M13 15h3',
    plugins: 'M9 7V3M15 7V3M6 7h12v4a6 6 0 0 1-12 0zM12 17v4',
    keybindings: 'M3 7h18v10H3zM7 11h1M11 11h1M15 11h1M8 14h8',
    commands: 'M13 3L5 13.5h6.5L10.5 21 19 10.5h-6.5z',
}

export const GLOBAL_SETTINGS_GROUPS: SettingsNavGroup[] = [
    {
        id: 'ai',
        label: 'AI',
        color: '#E8710A',
        scope: 'global',
        sections: [
            {
                id: 'models',
                label: 'AI Models',
                group: 'ai',
                scope: 'global',
                iconPath: SECTION_ICONS.models,
                component: AiModelsSection,
            },
            {
                id: 'agents',
                label: 'Agents',
                group: 'ai',
                scope: 'global',
                iconPath: SECTION_ICONS.agents,
                component: LegacyAgentsSection,
            },
            {
                id: 'mcp',
                label: 'MCP servers',
                group: 'ai',
                scope: 'global',
                iconPath: SECTION_ICONS.mcp,
                component: SettingsPlaceholder,
                placeholder: true,
                description: 'Global MCP server configuration will appear here.',
            },
            {
                id: 'workflows',
                label: 'Workflows',
                group: 'ai',
                scope: 'global',
                iconPath: SECTION_ICONS.workflows,
                component: SettingsPlaceholder,
                placeholder: true,
                description: 'Global workflow definitions will appear here.',
            },
        ],
    },
    {
        id: 'app',
        label: 'App',
        color: '#2F6FB0',
        scope: 'global',
        sections: [
            {
                id: 'general',
                label: 'General',
                group: 'app',
                scope: 'global',
                iconPath: SECTION_ICONS.general,
                component: SettingsPlaceholder,
                placeholder: true,
                description: 'General application preferences will appear here.',
            },
            {
                id: 'editor',
                label: 'Editor',
                group: 'app',
                scope: 'global',
                iconPath: SECTION_ICONS.editor,
                component: LegacyEditorSection,
            },
            {
                id: 'terminal',
                label: 'Terminal',
                group: 'app',
                scope: 'global',
                iconPath: SECTION_ICONS.terminal,
                component: SettingsPlaceholder,
                placeholder: true,
                description: 'Terminal shell and profile preferences will appear here.',
            },
            {
                id: 'plugins',
                label: 'Plugins',
                group: 'app',
                scope: 'global',
                iconPath: SECTION_ICONS.plugins,
                component: PluginsTab,
            },
            {
                id: 'keybindings',
                label: 'Keybindings',
                group: 'app',
                scope: 'global',
                iconPath: SECTION_ICONS.keybindings,
                component: SettingsPlaceholder,
                placeholder: true,
                description: 'Keyboard shortcut configuration will appear here.',
            },
        ],
    },
]

export const PROJECT_SETTINGS_GROUPS: SettingsNavGroup[] = [
    {
        id: 'project',
        label: 'Project',
        color: '#F5BC00',
        scope: 'project',
        sections: [
            {
                id: 'general',
                label: 'General',
                group: 'project',
                scope: 'project',
                iconPath: SECTION_ICONS.general,
                component: SettingsPlaceholder,
                placeholder: true,
                description: 'Project metadata, base branch, and repository settings will appear here.',
                summaryKey: 'general',
            },
            {
                id: 'commands',
                label: 'Commands',
                group: 'project',
                scope: 'project',
                iconPath: SECTION_ICONS.commands,
                component: ProjectCommandsSection,
                summaryKey: 'commands',
            },
            {
                id: 'plugins',
                label: 'Plugins',
                group: 'project',
                scope: 'project',
                iconPath: SECTION_ICONS.plugins,
                component: SettingsPlaceholder,
                placeholder: true,
                description: 'Per-project plugin overrides will appear here.',
                summaryKey: 'plugins',
            },
        ],
    },
    {
        id: 'ai',
        label: 'AI',
        color: '#E8710A',
        scope: 'project',
        sections: [
            {
                id: 'agents',
                label: 'Agents',
                group: 'ai',
                scope: 'project',
                iconPath: SECTION_ICONS.agents,
                component: SettingsPlaceholder,
                placeholder: true,
                description: 'Project agent prompt and template overrides will appear here.',
                summaryKey: 'agents',
            },
            {
                id: 'mcp',
                label: 'MCP servers',
                group: 'ai',
                scope: 'project',
                iconPath: SECTION_ICONS.mcp,
                component: SettingsPlaceholder,
                placeholder: true,
                description: 'Project MCP server overrides will appear here.',
                summaryKey: 'mcp',
            },
            {
                id: 'workflow',
                label: 'Workflow',
                group: 'ai',
                scope: 'project',
                iconPath: SECTION_ICONS.workflow,
                component: SettingsPlaceholder,
                placeholder: true,
                description: 'Project workflow selection and custom steps will appear here.',
                summaryKey: 'workflow',
            },
        ],
    },
]

export const SETTINGS_GROUPS: SettingsNavGroup[] = [
    ...GLOBAL_SETTINGS_GROUPS,
    ...PROJECT_SETTINGS_GROUPS,
]

export const DEFAULT_SECTION_BY_SCOPE: Record<SettingsScope, string> = {
    global: 'models',
    project: 'general',
}

const SECTION_ALIASES: Record<SettingsScope, Record<string, string>> = {
    global: {
        ai: 'models',
        appearance: 'editor',
        prompts: 'agents',
        keys: 'keybindings',
    },
    project: {
        prompts: 'agents',
        integrations: 'plugins',
    },
}

export function getGroupsForScope(scope: SettingsScope): SettingsNavGroup[] {
    return scope === 'project' ? PROJECT_SETTINGS_GROUPS : GLOBAL_SETTINGS_GROUPS
}

export function getSectionsForScope(scope: SettingsScope): SettingsSectionDefinition[] {
    return getGroupsForScope(scope).flatMap(group => group.sections)
}

export function findSection(
    scope: SettingsScope,
    rawId: string | null | undefined,
): SettingsSectionDefinition {
    const sections = getSectionsForScope(scope)
    if (rawId) {
        const normalized = SECTION_ALIASES[scope][rawId] ?? rawId
        const matched = sections.find(section => section.id === normalized)
        if (matched) return matched
    }
    const defaultId = DEFAULT_SECTION_BY_SCOPE[scope]
    return sections.find(section => section.id === defaultId) ?? sections[0]
}
