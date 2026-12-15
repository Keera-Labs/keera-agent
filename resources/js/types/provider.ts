export interface AIProvider {
    slug: string
    name: string
    models: string[]
    thinking_levels?: string[]
    enabled?: boolean
    config_dir?: string
    default_config_dir?: string
    cli_available?: boolean
    cli_binary?: string | null
    cli_status?: string
}

export interface GlobalSettings {
    max_agents_per_project?: number
    providers?: AIProvider[]
    provider_models?: Record<string, string[]>
    default_provider?: string
    enforce_default_provider?: boolean
    provider_distribution?: ProviderDistribution
    distribution_providers?: string[]
    provider_enabled?: Record<string, boolean>
    provider_config_dirs?: Record<string, string>
    claude_separate_config_per_agent?: boolean
    complexity_models?: Record<string, ComplexityModels>
    complexity_thinking_levels?: Record<string, ComplexityThinkingLevels>
}

export type ProviderDistribution = 'default' | 'even' | 'auto'
export type Complexity = 'easy' | 'medium' | 'hard'
export type ComplexityModels = Record<Complexity, string>
export type ComplexityThinkingLevels = Record<Complexity, string | null>

export function savedModelForComplexity(settings: GlobalSettings | undefined, provider: string, complexity: string): string | undefined {
    return settings?.complexity_models?.[provider]?.[complexity as Complexity]
}

export const FALLBACK_PROVIDERS: AIProvider[] = [
    { slug: 'codex', name: 'Codex', models: ['gpt-5.6-luna', 'gpt-5.6-terra', 'gpt-5.6-sol'] },
    {
        slug: 'claude',
        name: 'Claude',
        models: ['claude-opus-5', 'claude-sonnet-5', 'claude-fable-5'],
    },
    { slug: 'gemini', name: 'Gemini CLI', models: ['gemini-3.8-flash'] },
]

export function modelsForProvider(providers: AIProvider[], slug: string): string[] {
    return providers.find(provider => provider.slug === slug)?.models ?? []
}

const COMPLEXITY_MODELS: Record<string, Record<string, string>> = {
    gemini: { easy: 'gemini-3.8-flash', medium: 'gemini-3.8-flash', hard: 'gemini-3.8-flash' },
    codex: {
        easy: 'gpt-5.6-luna',
        medium: 'gpt-5.6-terra',
        hard: 'gpt-5.6-sol',
    },
    claude: {
        easy: 'claude-sonnet-5',
        medium: 'claude-opus-5',
        hard: 'claude-fable-5',
    },
}

export function modelForProviderComplexity(provider: string, complexity: string): string {
    return COMPLEXITY_MODELS[provider]?.[complexity] ?? ''
}

export function reconcileComplexityModels(
    provider: string,
    models: string[],
    current: Partial<ComplexityModels>,
): ComplexityModels {
    return (['easy', 'medium', 'hard'] as const).reduce((resolved, complexity) => {
        const selected = current[complexity]
        const defaultModel = modelForProviderComplexity(provider, complexity)
        resolved[complexity] = models.includes(selected ?? '')
            ? selected!
            : (models.includes(defaultModel) ? defaultModel : (models[0] ?? ''))
        return resolved
    }, {} as ComplexityModels)
}

export function reconcileThinkingLevels(
    levels: string[],
    current: Partial<ComplexityThinkingLevels>,
): ComplexityThinkingLevels {
    return (['easy', 'medium', 'hard'] as const).reduce((resolved, complexity) => {
        const selected = current[complexity]
        resolved[complexity] = selected && levels.includes(selected) ? selected : null
        return resolved
    }, {} as ComplexityThinkingLevels)
}
