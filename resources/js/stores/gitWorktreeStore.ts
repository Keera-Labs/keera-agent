import { createProjectSelectionStore } from '@/stores/createProjectSelectionStore'

export const useGitWorktreeStore = createProjectSelectionStore('gitWorktree', 'keera.git.worktree')
