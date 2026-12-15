export interface Workspace {
    id: number
    name: string
    description: string | null
    /** Claude Code's CLAUDE_CONFIG_DIR for this workspace's agents; null keeps ~/.claude. */
    claude_config_dir: string | null
}

export interface Project {
    id: number
    name: string
    slug: string
    path: string
    language: string
    workspace_id: number | null
    claude_status: 'running' | 'idle' | null
    system_prompt: string | null
    color?: string | null
    base_branch?: string | null
    worktrees_dir?: string | null
    worktree_copy_paths?: string[]
}

export interface Task {
    id: number
    project_id: number
    title: string
    body: string | null
    priority: 'low' | 'medium' | 'high'
    assignees: string[]
    acceptance_criteria: string[]
    testing_methods: string[]
    validation_steps: string[]
    status: 'pending' | 'in_progress' | 'in_review' | 'completed' | 'cancelled'
    pr_number: number | null
    pr_url: string | null
    branch: string | null
    additions: number | null
    deletions: number | null
    review_note: string | null
    progress_step: number | null
    progress_total: number | null
    created_at: string
    completed_at: string | null
}
