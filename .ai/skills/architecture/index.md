# Architecture Guidelines

Stack-agnostic engineering architecture standards for backend services, APIs, and multi-client applications across Python, Node/TypeScript, and mobile codebases.

## When to Consult

Read these guidelines before:

- Creating a new feature, domain module, endpoint, or background worker
- Designing layer boundaries, repository queries, write actions, or vendor integrations
- Changing API response shapes, HTTP status codes, or exception-handling behavior
- Reviewing structural changes or writing Architecture Decision Records (ADRs)

## Precedence

When rules overlap, apply them in this order:

1. **Project `AGENTS.md` and project ADRs** — repository-specific decisions always win
2. **General architecture guidelines (`architecture/`)** — baseline structural rules
3. **Framework or language defaults** — idiomatic patterns that stay within the architectural boundaries above

## Index

| Document | Scope |
| --- | --- |
| [`001-architecture.md`](./001-architecture.md) | Core architecture: inward-flowing DDD layering, CQRS-lite read/write separation, strict 7-verb resourceful controllers, boundary validation, JSON API envelope & status codes, and ADRs / multi-client contracts |
| [`002-exception-handling.md`](./002-exception-handling.md) | Exception handling: don't catch by default — wrong-vs-right examples (catch-and-return-500 in controllers), typed domain exceptions mapped by the global handler, and the four allowed catch cases (translation, fallback, cleanup, non-HTTP boundaries) |
| [`003-comments.md`](./003-comments.md) | Comments: no comments by default — code must explain itself; comments allowed only for decisions, non-obvious conventions/flows, and external constraints |
| [`004-repositories-and-resources.md`](./004-repositories-and-resources.md) | Repositories, query builder, and resources: domain repository layout, `CacheRepository` auto-caching, Spatie v7-style fluent filtering/sorting/includes/pagination, typed `QueryRequest` sparse fieldsets, declarative Pydantic `Resource` classes (`@computed_field`, `to_meta`, `with_response`, `to_type`, `to_id`), nested includes, and automatic OpenAPI docs |

## Adding New Architecture Rules

Extend this pack with sequentially numbered documents (`004-<topic>.md`, `005-<topic>.md`, ...) and add each new document to the index table above. Keep each file focused, stack-agnostic, and actionable.
