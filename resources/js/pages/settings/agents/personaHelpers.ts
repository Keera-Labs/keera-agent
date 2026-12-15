import type { WorkflowStep } from '@/queries/workflowsQuery'
import type { AgentTemplate, TemplateComplexity } from '@/types/agent'

export interface PersonaPalette {
    bg: string
    accent: string
    border: string
}

const PALETTE_BY_KEY: Record<string, PersonaPalette> = {
    pm: { bg: '#F1EAFE', accent: '#6D28D9', border: '#D9C8FB' },
    software_engineer: { bg: '#E3F2EF', accent: '#0B6E63', border: '#B7DDD6' },
    reviewer: { bg: '#E6EFFA', accent: '#2F6FB0', border: '#C3D6EE' },
    qa: { bg: '#FFF0E5', accent: '#C2410C', border: '#F6CFB4' },
    full_auto: { bg: '#FDECEC', accent: '#B42318', border: '#F3C3BE' },
}

const DEFAULT_PALETTE: PersonaPalette = {
    bg: '#F2F1EE',
    accent: '#3D3C39',
    border: '#9A9893',
}

export function personaPalette(template: Pick<AgentTemplate, 'agent_type' | 'name' | 'dangerously_skip_permissions'>): PersonaPalette {
    const lowerName = template.name.toLowerCase()
    if (lowerName.includes('full auto')) {
        return PALETTE_BY_KEY.full_auto
    }
    if (lowerName.includes('review')) {
        return PALETTE_BY_KEY.reviewer
    }
    return PALETTE_BY_KEY[template.agent_type] ?? DEFAULT_PALETTE
}

export function personaInitials(name: string): string {
    const trimmed = name.trim()
    if (!trimmed) return 'AG'
    const words = trimmed.split(/\s+/)
    const raw = words.length > 1 ? words.map(w => w.charAt(0)).join('') : trimmed
    return raw.slice(0, 2).toUpperCase()
}

export interface ProviderOption {
    value: string
    label: string
    fullLabel: string
}

export const PROVIDER_OPTIONS: ProviderOption[] = [
    { value: 'auto', label: 'Auto', fullLabel: 'Auto' },
    { value: 'claude', label: 'Claude', fullLabel: 'Claude' },
    { value: 'codex', label: 'Codex', fullLabel: 'Codex' },
    { value: 'gemini', label: 'Gemini', fullLabel: 'Gemini CLI' },
]

export function providerLabel(slug: string): string {
    return PROVIDER_OPTIONS.find(opt => opt.value === slug)?.label ?? slug
}

export function providerFullLabel(slug: string): string {
    return PROVIDER_OPTIONS.find(opt => opt.value === slug)?.fullLabel ?? slug
}

export interface ComplexityOption {
    value: TemplateComplexity
    label: string
    chipLabel: string
    hint: string
}

export const COMPLEXITY_OPTIONS: ComplexityOption[] = [
    {
        value: 'auto',
        label: 'Auto',
        chipLabel: 'Auto complexity',
        hint: 'Judged per task, then uses that tier’s model in AI Models.',
    },
    {
        value: 'easy',
        label: 'Easy',
        chipLabel: 'Easy',
        hint: 'Always uses the Easy model of its provider.',
    },
    {
        value: 'medium',
        label: 'Medium',
        chipLabel: 'Medium',
        hint: 'Always uses the Medium model of its provider.',
    },
    {
        value: 'hard',
        label: 'Hard',
        chipLabel: 'Hard',
        hint: 'Always uses the Hard model of its provider.',
    },
]

export function complexityOption(value: TemplateComplexity | string | undefined): ComplexityOption {
    return COMPLEXITY_OPTIONS.find(opt => opt.value === value) ?? COMPLEXITY_OPTIONS[0]
}

export interface FallbackWorkflowStep {
    name: string
    rule: string
}

export const FALLBACK_WORKFLOW_NAME = 'Full review'

export const FALLBACK_WORKFLOW_STEPS: FallbackWorkflowStep[] = [
    { name: 'Build', rule: 'Software Engineer. Done when tests pass.' },
    { name: 'Self-review', rule: 'Same engineer. Done when the checklist is complete; if not, back to Build.' },
    { name: 'Peer review', rule: 'Code Reviewer. Done when the reviewer approves; if not, back to Build.' },
    { name: 'QA', rule: 'QA. Done when QA signs off; if not, back to Build.' },
    { name: 'Merge', rule: 'You. Done when you approve the PR; if not, ask me.' },
]

export const PROMPT_VARIABLES = [
    { token: '{project.name}', description: 'Project name' },
    { token: '{repo.path}', description: 'Repository path' },
    { token: '{base.branch}', description: 'Base git branch' },
    { token: '{workflow.steps}', description: 'Ordered workflow steps' },
] as const

export interface PromptSegment {
    kind: 'text' | 'var' | 'code'
    text: string
}

export function formatWorkflowStepRule(step: Pick<WorkflowStep, 'role' | 'pass_condition' | 'fail_action'>): string {
    const failPart = step.fail_action ? `; if not, ${step.fail_action}` : ''
    return `${step.role}. Done when ${step.pass_condition}${failPart}.`
}

export function parsePromptParagraphs(
    text: string,
    variables: Record<string, string>,
): PromptSegment[][] {
    return text
        .split(/\n\s*\n+/)
        .filter(paragraph => paragraph.trim().length > 0)
        .map(paragraph =>
            paragraph
                .split(/(\{[a-z.]+\}|`[^`]+`)/)
                .filter(part => part.length > 0)
                .map((part): PromptSegment => {
                    if (part.startsWith('{') && variables[part] !== undefined) {
                        return { kind: 'var', text: variables[part] }
                    }
                    if (part.startsWith('`') && part.endsWith('`') && part.length >= 2) {
                        return { kind: 'code', text: part.slice(1, -1) }
                    }
                    return { kind: 'text', text: part }
                }),
        )
}
