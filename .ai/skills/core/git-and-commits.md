# Git & Commit Standards

## Branching
- Never commit directly to `main` or `dev`. Cut short-lived feature or fix branches from the integration branch.
- Use descriptive branch names with a type prefix: `feat/<slug>`, `fix/<slug>`, `refactor/<slug>`, `chore/<slug>`.
- Keep branches focused on a single logical change so reviews stay small and reversible.

## Commit Messages
- Follow Conventional Commits: `<type>: <short imperative summary>` (`feat`, `fix`, `refactor`, `test`, `docs`, `chore`).
- Keep the subject line under 72 characters without a trailing period.
- Explain **why** the change is needed and **how** it works in the body when the diff is non-trivial:

```text
feat: add retry backoff for webhook delivery

Why:
- Transient 5xx responses were dropping events permanently.

How:
- Added exponential backoff with jitter up to 3 attempts in WebhookDispatcher.
```

## Hygiene
- Never commit secrets, `.env` files, local IDE state, or generated build artifacts.
- Rebase or merge cleanly before opening a pull request; avoid noisy merge commits inside feature branches.
- Run the test suite and linters before pushing.
