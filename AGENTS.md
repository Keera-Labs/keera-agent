# AGENTS.md

This file provides guidance to AI coding agents working in this repository.

## Branching strategy

- `dev` is the integration branch — **all pull requests target `dev`, not `main`.**
- `main` is the stable/release branch; `dev` is periodically merged into `main` to cut a release.
- Cut feature/task branches off `dev` and open their PRs back into `dev`.
- PRs are never auto-merged. A PR only merges after explicit review approval — merging is a manual, deliberate action, not an automated step.

## Coding Standards

1. No comments: Do not write comments or docstrings. Express intent through naming, arguments, and clear structure instead. If a piece of code seems to need a comment to be understood, restructure it until it does not.
2. Commit message format: write a message in a format that follows the conventional commit message format.
   ```text
   feat/fix/test/docs/refactor/chore: {}

   Why: explain in bullet points why this feature/fix was necessary.

   How: explain in bullet points how this feature/fix was implemented.
   ```

3. When adding or changing exception handling, `try/except` logic, or error reporting, use `.ai/skills/exception-handling/SKILL.md` alongside `.ai/skills/architecture/002-exception-handling.md`.

4. When adding or changing JSON responses, response schemas, or HTTP status codes, use `.ai/skills/api-response-standard/SKILL.md`.

5. For routes and controllers, use `.ai/skills/fastapi-startkit/fastapi/SKILL.md` and `.ai/skills/fastapi-startkit/routing-and-controllers.md`.

6. When starting a feature or task, consult `.ai/skills/architecture/SKILL.md` and `.ai/skills/architecture/index.md` for HTTP layers, business logic, and boundaries.

7. For the ORM, migrations and query builder, use `.ai/skills/fastapi-startkit/database.md` and `.ai/skills/architecture/004-repositories-and-resources.md`; for Inertia pages, use `.ai/skills/fastapi-startkit/inertia.md`; for framework conventions and testing, use `.ai/skills/fastapi-startkit/conventions.md` and `.ai/skills/fastapi-startkit/testing.md`; for clean code, git workflow and code review, use `.ai/skills/core/clean-code-principles.md`, `.ai/skills/core/git-and-commits.md` and `.ai/skills/core/code-review.md`; for Vue components, state and queries under `resources/js`, use `.ai/skills/frontend/SKILL.md`.

Agent skills and guidelines live in `.ai/skills/` (installed packs from `fastapi-startkit/fastapi-startkit-guidelines` are tracked in `.ai/skills/.manifest.json` and indexed in the managed Engineering Guidelines block below) so every provider reads the same files; do not add provider-specific copies such as `.claude/skills/`. When rules overlap, apply precedence: project `AGENTS.md` and project-specific `SKILL.md` files first, then `.ai/skills/architecture/`, then `.ai/skills/fastapi-startkit/`.

## Commands

**Install dependencies:**
```bash
uv sync          # Python deps
npm install      # JS deps
```

**Run migrations:**
```bash
uv run python artisan db:migrate                 # dev database
uv run python artisan db:migrate --env=testing   # test database (run before pytest)
```

**Start dev server (runs FastAPI + Vite concurrently):**
```bash
npm run dev
```

**Run all tests:**
```bash
uv run pytest
```

**Run a single test file:**
```bash
uv run pytest tests/test_projects.py
```

**Run a single test by name:**
```bash
uv run pytest tests/test_projects.py::TestProjects::test_create_project
```

**Type-check frontend:**
```bash
npm run types:check
```

**Run frontend tests (vitest):**
```bash
npm run test:frontend
```

**Build and deploy to dist/ (patches env, runs migrations, starts server on :4545):**
```bash
bash bin/build.sh          # full build
bash bin/build.sh --no-build  # skip Vite, just sync files
```

## Architecture

### Stack
- **Backend:** Python 3.13+, FastAPI via `fastapi-startkit` framework, Masonite ORM (async), SQLite
- **Frontend:** Vue 3 (`<script setup lang="ts">` SFCs) + TypeScript, Inertia.js via `@inertiajs/vue3` (server-driven SPA), Pinia + Pinia Colada, Vite, Tailwind CSS v4, vitest
- **Terminal:** xterm.js on the frontend, PTY via Python's `pty` module on the backend over WebSocket

### Request flow
1. FastAPI routes are defined in `routes/web.py` and loaded via `providers/app_provider.py` at boot
2. Page routes render Inertia responses (`Inertia.render("ComponentName", props)`) — the frontend receives props directly without a separate API call
3. API routes return `JSONResponse` directly from controllers
4. The frontend uses the `@inertiajs/vue3` router (`router.visit(url)`) for navigation; the layout never unmounts (persistent)

### Key architectural decisions

**Persistent layout pattern:** `resources/js/app.ts` resolves every page from `resources/js/pages/<Name>.vue` and wraps it in `layouts/AppLayout.vue` as the default layout (plus `layouts/ProjectLayout.vue` when the page has a `project` prop), so `AppLayout` never unmounts across navigations. An unknown page name throws a clear error naming the missing `.vue` file. Terminal sessions and their WebSockets are owned by the Pinia store `stores/appLayoutStore.ts` (via `composables/useTerminalSessions.ts`), not by a component, so they live for the app's lifetime and survive page transitions; xterm objects are kept raw with `markRaw`.

**Frontend state and data:**
- Server data is fetched with Pinia Colada queries in `resources/js/queries/` (e.g. `useProjects`, `useTasks`); after a mutation, invalidate the matching key (`useQueryCache().invalidateQueries({ key: PROJECTS_QUERY_KEY })`).
- Shared client state lives in Pinia stores in `resources/js/stores/`.
- Reusable logic lives in composables in `resources/js/composables/` (`useX` functions).

**Terminal sessions:** Each project gets one PTY process on the backend spawned via WebSocket connection at `/{project}/ws?path=...`. On connect, the backend auto-runs `claude --continue`; if the output contains "No conversation found to continue" it falls back to `claude`. Terminal output is stripped of ANSI codes and persisted to `terminal_outputs`. The in-process `connections` dict in `terminal_controller.py` maps `project_path → WebSocket` and is used by `claude_hook_controller.py` to push `claude_stopped` events to the frontend.

**Claude Stop hook:** `ClaudeHookAction` (`app/actions/claude_hook_action.py`) upserts keera's HTTP hooks into a directory's own `.claude/settings.json` (never `~/.claude/settings.json`), including a Stop hook pointing to `/api/claude-stopped`; keera hooks are matched by URL path, so re-running it is idempotent. It runs when a project is created or its path changes, and `artisan claude:hook` re-syncs the app's own directory plus every project; nothing is written on `AppProvider.boot`, which only registers the command. Hook URLs come from `hook_base_url()`: always `127.0.0.1` on the `KEERA_APP_URL` port, because Claude Code blocks HTTP hooks whose host resolves to a private address (LAN, or Tailscale's `100.64.0.0/10`) and allows only loopback; set `KEERA_HOOK_URL` to override it. `bin/build.sh` patches `KEERA_APP_URL=http://127.0.0.1:4545` into `dist/.env`, then runs `artisan claude:hook` from `dist/`, which writes `dist/.claude/settings.json` and re-points the hooks of every project in dist's database at :4545. Installs that ran b90d952 (May 20), before 60f7d0e moved hooks per-directory on May 21, may still have a user-level `claude-started` entry in `~/.claude/settings.json`; it is harmless (a non-2xx HTTP hook response does not block the prompt) and can be removed by hand.

**Agent status hooks:** `ClaudeHookAction` also registers PreToolUse (`AskUserQuestion`), Notification (`permission_prompt|elicitation_dialog`), PermissionRequest, PostToolUse and UserPromptSubmit hooks pointing to `/api/agent-hook-events`, which move an agent between `running` and `needs_input` (with `attention_kind`/`attention_prompt`). PermissionRequest carries the tool name and input, so Inbox permission items show what Allow approves; the generic permission Notification is only a fallback. Permission events for `AskUserQuestion` itself are ignored (its dialog is the question), and every pending Inbox item for an agent is settled on UserPromptSubmit, Stop, or when an answer is delivered. A PostToolUse settles only pending permissions and the question with its own `tool_use_id`, and never resumes an agent that still has a pending question, because unrelated tool calls (parallel batches, subagents) keep firing while the question dialog is open. Agent PTYs get `KEERA_AGENT_ID` in their env and the hooks echo it back as the `X-Keera-Agent-Id` header, so events (and Stop) are attributed to one agent (falling back to the `.claude/worktrees/agent-<id>` cwd). An unattributed Stop only marks the project idle and never touches agents; any attributed PostToolUse/UserPromptSubmit sets a non-running agent back to `running`, so a wrongly-stopped agent self-heals on its next tool call. Agent worktrees check out the committed `.claude/settings.json`, so a project that commits it must commit the synced hooks (`artisan claude:hook`) too. Hooks keera no longer serves are listed in `_RETIRED_HOOKS` and removed on every sync, leaving user-defined hooks untouched.

**Route ordering:** In `routes/web.py`, API routes must be registered before the `/{project}` wildcard page route. The `Router` wrapper exposes `get`, `post`, `put`, `patch` and `delete` helpers, so register every verb with `router.<method>(...)`.

**Telescope:** `fastapi-startkit-telescope` (debug dashboard at `/telescope`) is registered right after `FastAPIProvider` so its router precedes the `/{project}` wildcard, and is off unless `TELESCOPE_ENABLED=true` (see `.env.example`; tables come from the `create_telescope_tables` migration). It is pinned with `fastapi-startkit<0.78.3` because telescope 0.1.1 cannot register on 0.78.3 (upstream issue #36). `TelescopeGuardProvider` makes `/telescope` loopback-only (404 otherwise) and registers the rejection rules in `app/services/telescope_rules.py`: hook, polling, asset, settings/MCP/plugin/relay/file-content requests and queries on secret tables are never recorded; `config/telescope.py` caps retention (24h, 500 entries); `app/services/telescope_redaction.py` scrubs every stored entry (normalised substring key match on headers, query, form, JSON bodies, responses, plus Bearer/GitHub/sk-/xox/JWT value patterns in SQL bindings and text).

**Data model relationships:**
- `Workspace` has many `Projects` (via `workspace_id` FK, nullable — projects can be unassigned)
- `Project` has many `Tasks` (via `project_id` FK)
- `Project` has many `TerminalSession` records; tracks `last_session_id` and `claude_status` (`running`/`idle`)
- `TerminalSession` has many `TerminalOutput` records

### Directory layout
- `app/controllers/` — one file per resource, plain async functions (no class-based views)
- `app/models/` — minimal Masonite ORM models (just `__table__` declaration; schema is in migrations)
- `databases/migrations/` — timestamped migration files; filename prefix determines run order
- `routes/web.py` — all routes in one file
- `resources/js/app.ts` — Inertia entry point: page resolution and the persistent default layout
- `resources/js/layouts/AppLayout.vue` — the persistent shell (sidebar, terminals, modals via `ModalLayer.vue`)
- `resources/js/{queries,stores,composables}/` — Pinia Colada queries, Pinia stores and composables
- `config/` — dataclass-based config objects passed to providers at boot; reads env via `env()` from `fastapi_startkit.environment`
- `bootstrap/application.py` — provider registration order matters (Database before FastAPI, Vite before Inertia)
- `storage/keera.db` — SQLite database file (gitignored)
- `dist/` — output of `bin/build.sh`; self-contained deployable with patched `.env` and built assets

### Frontend structure
- `resources/js/components/` holds **only** reusable, cross-page components (used by two or more pages).
- Page-specific components live co-located with their page under `resources/js/pages/<page>/`, not in `components/`.
- Canonical example: the Dashboard's sub-components (`StatCard`, `ProjectCard`, `DashboardBody`, etc.) live in `resources/js/pages/dashboard/` alongside the `pages/Dashboard.vue` entry (see PR #204).
- Case-sensitivity note: a page entry (`pages/Dashboard.vue`) and its folder (`pages/dashboard/`) differ only in case, so import the folder's barrel via an explicit `@/pages/dashboard/index` path — a bare `@/pages/dashboard` resolves to the entry file on case-insensitive filesystems.

### Adding a new resource
1. Create `databases/migrations/YYYY_MM_DD_HHMMSS_create_<table>.py` with `up`/`down` async methods
2. Create `app/models/<Model>.py` with `__table__`
3. Create `app/controllers/<resource>_controller.py` with async handler functions
4. Wire routes in `routes/web.py` (API routes before the `/{project}` wildcard)
5. Run `uv run python artisan db:migrate`

**Controller method naming:** Name controller methods with resourceful RESTful action verbs — `index` (list), `show` (single), `store` (create), `update` (edit), `destroy` (delete), plus `create`/`edit` for form endpoints. Prefer these over ad-hoc verb-noun names: a GET/POST pair for a sub-resource should read as `show`/`store` (or `index`/`update`) on its own controller, not `get_default`/`set_default` on an unrelated one. When a resource grows its own verbs, give it its own `<resource>_controller.py`.

### Testing
Tests are async unittest and hit a real DB (no mocks).

**Reference example:** `app/controllers/task_controller.py` + `tests/features/test_task_controller.py` are the canonical pattern to copy when adding a resource — Pydantic request models for validation (`app/requests/task_request.py`), JSON columns typed as `list` on the model so the ORM casts them, a `JsonResource` subclass for output (`app/resources/task_resource.py`), and factory-driven tests.

**Conventions:**
- Base class `tests/test_case.py::TestCase` (wraps `HttpTestCase`); feature/controller tests live in `tests/features/`.
- Mix in `fastapi_startkit.masoniteorm.testing.DatabaseTransaction` to wrap each test in a transaction that rolls back — no manual cleanup needed for direct model writes. Note: writes made through the HTTP app commit on a separate connection and are **not** rolled back, so assert on the entities a test created (by title/id) rather than on global row counts.
- Seed data with factories in `databases/factories/` (e.g. `ProjectFactory`, `TaskFactory`): `await TaskFactory.new().create(project_id=...)` to persist, `(await TaskFactory.new().make()).serialize()` to build a request payload.

**Run the migrations on the test database before running tests the first time:**
```bash
uv run python artisan db:migrate --env=testing
```

<fastapi-startkit-guidelines>
## Engineering Guidelines

Follow the installed guideline files below:

- `.ai/skills/architecture/001-architecture.md`
- `.ai/skills/architecture/002-exception-handling.md`
- `.ai/skills/architecture/003-comments.md`
- `.ai/skills/architecture/004-repositories-and-resources.md`
- `.ai/skills/architecture/SKILL.md`
- `.ai/skills/architecture/index.md`
- `.ai/skills/core/clean-code-principles.md`
- `.ai/skills/core/code-review.md`
- `.ai/skills/core/git-and-commits.md`
- `.ai/skills/fastapi-startkit/ai.md`
- `.ai/skills/fastapi-startkit/conventions.md`
- `.ai/skills/fastapi-startkit/database.md`
- `.ai/skills/fastapi-startkit/fastapi/SKILL.md`
- `.ai/skills/fastapi-startkit/inertia.md`
- `.ai/skills/fastapi-startkit/routing-and-controllers.md`
- `.ai/skills/fastapi-startkit/testing.md`
</fastapi-startkit-guidelines>
