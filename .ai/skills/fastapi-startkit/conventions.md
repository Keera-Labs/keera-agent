# Application Conventions

## Application Lifecycle
- `Application(base_path)` creates the service container singleton. Do not pass `env=`; the argument is deprecated.
- `load_environment()` layers `.env`, then `.env.{APP_ENV}`; variables already set in the process environment always win. Under pytest, `.env.testing` is detected automatically.
- Providers boot in two phases: `register()` only binds into the container; `boot()` runs after every provider is registered and is the only place to resolve other services.
- `app.fastapi` is created lazily; HTTP routes delegate to that FastAPI instance.

## Configuration
- Define each config as a `@dataclass` whose fields read from the environment with `env()`; never read `os.environ` in application code.
- Register configs in the container (`config.set("redis", RedisConfig())`) and read them by dotted key (`Config.get("redis.host")`).

```python
from dataclasses import dataclass
from fastapi_startkit.environment import env

@dataclass
class RedisConfig:
    host: str = env("REDIS_HOST", "localhost")
    port: int = env("REDIS_PORT", 6379)
```

## Service Container & Facades
- Bind services with `bind(key, value)`, resolve with `make(key)`, and auto-wire type-hinted callables with `resolve(obj)`.
- Facades (`Config`, `Log`, `DB`, ...) are static access to container services and require a booted `Application`. Prefer constructor or parameter injection in domain code; use facades at the edges.

## Routes
- Group routes by access level with separate `Router` instances (`guest`, `auth`) and attach shared dependencies at the router level, for example `Router(dependencies=[Depends(auth_middleware)])`.
- Register CRUD with `router.resource(...)`; narrow it with `only=` / `excepts=` instead of declaring routes by hand.

## Code Style
- No explanatory comments or docstrings; express intent through names, arguments, and structure. Comments are only for behavioural directives required by tooling.
- Do not modify core abstractions (Container, Application, Model, Provider, Facades) unless explicitly necessary; they affect every downstream application.

## Decisions
- Record any change that makes a new architectural decision as an ADR in `docs/adr/` (problem, alternatives, chosen design, implementation, validation) and add it to the `docs/adr/AGENTS.md` index with date, title, and a short summary.
- When an ADR on the same topic exists, append a dated `## YYYY-MM-DD: <title>` section and refresh its index entry instead of writing a new file.
- Bug fixes do not need an ADR unless the fix makes a new decision.

## Console
- The CLI is built on Cleo and run through `uv run artisan`. Database commands live under the `db:` namespace (`db:make:model`, `db:make:migration`, `db:migrate`, `db:seed`).
