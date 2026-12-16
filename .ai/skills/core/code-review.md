# Code Review Standards

## Author Checklist
- Keep pull requests small and cohesive; split unrelated refactors from feature work.
- Include a concise description explaining the problem, approach, and how the change was verified.
- Self-review the full diff before requesting review; remove debug statements and dead code.
- Ensure every new behavior or bug fix has a corresponding automated test.

## Reviewer Checklist
- Verify correctness, edge cases, failure modes, and security implications first — before style nits.
- Check that abstractions fit the problem without over-engineering or duplicating existing utilities.
- Confirm error handling fails loudly with actionable context rather than swallowing exceptions.
- Leave direct, constructive feedback that distinguishes blocking issues from optional suggestions.
