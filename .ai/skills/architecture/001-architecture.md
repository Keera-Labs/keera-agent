# 001 — Core Architecture Guidelines

These guidelines define stack-agnostic architectural standards for structuring applications across languages and frameworks (Python, Node/TypeScript, mobile, and beyond).

---

## 1. Inward-Flowing DDD Layering & Dependency Direction

Organize code into three explicit layers where all dependencies point inward toward the domain:

```text
application/<interface>/<feature>/   →  delivery (HTTP, CLI, workers, RPC)
domain/<domain>/                     →  pure business rules & contracts
infrastructure/                      →  vendor adapters, HTTP plumbing, DI, support
  services/<capability>/<vendor>/
  http/
  providers/
  support/
```

### Example Directory Layout

```text
src/
├── application/
│   └── api/
│       └── orders/
│           ├── controllers/
│           │   ├── order_controller.{py|php|rs}
│           │   └── order_cancel_controller.{py|php|rs}
│           ├── requests/
│           │   └── order_store_request.{py|php|rs}
│           └── resources/
│               └── order_resource.{py|php|rs}
├── domain/
│   └── orders/
│       ├── actions/
│       │   ├── order_store_action.{py|php|rs}
│       │   ├── order_cancel_store_action.{py|php|rs}
│       │   └── order_destroy_action.{py|php|rs}
│       ├── contracts/
│       │   └── payment_gateway.{py|php|rs}
│       ├── exceptions/
│       │   └── order_exceptions.{py|php|rs}
│       ├── filters/
│       │   └── order_filter.{py|php|rs}
│       ├── models/
│       │   └── order.{py|php|rs}
│       └── repositories/
│           └── order_repository.{py|php|rs}
└── infrastructure/
    ├── http/
    │   ├── domain_errors.{py|php|rs}
    │   └── exception_renderer.{py|php|rs}
    ├── providers/
    │   └── payment_service_provider.{py|php|rs}
    ├── services/
    │   └── payments/
    │       └── stripe/
    │           └── stripe_payment_gateway.{py|php|rs}
    └── support/
        └── money.{py|php|rs}
```

### Layer Responsibilities

- **`application/<interface>/<feature>/`**: Transport and delivery concerns — controllers, CLI handlers, queue consumers, request validators, and response resources/serializers. Translates incoming transport input into domain calls and formats domain results for the caller.
- **`domain/<domain>/`**: Entities/models, value objects, write actions, repositories, query filters, domain exceptions, and capability contracts (interfaces/protocols). Contains pure business rules with zero knowledge of HTTP, CLI, or third-party SDKs.
- **`infrastructure/`**:
  - `services/<capability>/<vendor>/`: Concrete vendor implementations of domain capability contracts (e.g., `services/payments/stripe/`, `services/mail/postmark/`, `services/ai/openai/`).
  - `http/`: Transport-level middleware, global exception renderer, and framework HTTP wiring.
  - `providers/`: Dependency injection / service container bindings connecting domain contracts to infrastructure implementations.
  - `support/`: Pure, stateless helper utilities with no business logic.

### Import Boundary Rules

- `application` and `infrastructure` depend inward on `domain`.
- `domain` **never** imports `application`, HTTP framework primitives (requests, responses, status codes, headers, cookies, sessions), or third-party vendor SDKs.
- Capability contracts live in `domain`; concrete vendor SDK wrappers live in `infrastructure/services/<capability>/<vendor>/` and are wired in `infrastructure/providers/`.
- `infrastructure/support/` imports **nothing** from `application`, `domain`, or other `infrastructure` modules (standard library / pure primitives only).

---

## 2. Read/Write Separation (CQRS-Lite)

Separate read paths from write paths so queries stay composable and mutations stay atomic and testable.

### Reads: Repository + Composable Filters + Typed Resource

- All reads flow through a **Repository** composed with **Filters**, and controllers transform results using a typed **Resource** / serializer.
- Repositories own listing, pagination, lookup, counting, and filtered queries.
- Filters are small, reusable query modifiers composed by the repository — never ad-hoc untyped filter dicts or raw query bags.
- **No read actions** (`*IndexAction`, `*ShowAction`, `*GetAction`).
- **No direct model/ORM queries in controllers.**

### Writes: Single-Purpose Domain Actions

- All state mutations flow through a single-purpose domain Action named `{Resource}{Method}Action` (e.g., `OrderStoreAction`, `UserUpdateAction`, `InvoiceDestroyAction`).
- Actions accept **plain validated values** (primitives, DTOs, or domain entities) — **never** HTTP request objects, auth/session objects, or framework context.
- Follow the `prepare(...).handle()` lifecycle: bind validated inputs in `prepare(...)` and execute the mutation in `handle()`.
- **Repositories have no write methods** (`create`, `update`, `save`, `delete`).
- **Controllers never call `create`, `update`, `save`, or `delete` directly** on models or the ORM.

---

## 3. Strict Resourceful Controllers

Controllers are thin transport adapters restricted to the 7 standard RESTful verbs:

| Verb | Purpose | JSON API |
| --- | --- | --- |
| `index` | List resources | Yes |
| `show` | Retrieve a single resource | Yes |
| `create` | Render creation form | Omit |
| `store` | Create a resource | Yes |
| `edit` | Render edit form | Omit |
| `update` | Update a resource | Yes |
| `destroy` | Delete a resource | Yes |

### Controller Rules

- **Zero custom verbs**: never add `approve`, `cancel`, `publish`, `suspend`, `export`, or `bulkUpdate` methods to a controller.
- **Zero private `_` helper methods** on controllers: any helper logic belongs in a request validator, filter, resource, repository, or action.
- **Model non-CRUD operations as sub-resource controllers**: when an operation does not fit a standard verb (e.g., publish/unpublish), treat the operation itself as a resource and give it its own controller using only the standard verbs. "Doing" the operation is `store`; "undoing" it is `destroy`; listing items in that state is `index`.

### Mapping Custom Operations to Resourceful Verbs

Each controller method maps 1:1 to a write Action named `{Resource}{Method}Action`, where the method is the resourceful verb — never the custom verb.

| Operation | Controller & Method | Route | Action |
| --- | --- | --- | --- |
| List published articles | `ArticlePublishController@index` | `GET /articles/published` | — (repository read) |
| Publish an article | `ArticlePublishController@store` | `POST /articles/{article}/publish` | `ArticlePublishStoreAction` |
| Unpublish an article | `ArticlePublishController@destroy` | `DELETE /articles/{article}/publish` | `ArticlePublishDestroyAction` |
| Suspend a user | `UserSuspendController@store` | `POST /users/{user}/suspend` | `UserSuspendStoreAction` |
| Lift a suspension | `UserSuspendController@destroy` | `DELETE /users/{user}/suspend` | `UserSuspendDestroyAction` |
| Cancel an order | `OrderCancelController@store` | `POST /orders/{order}/cancel` | `OrderCancelStoreAction` |

```text
// Bad: custom verbs on the main resource controller
ArticleController@publish     → ArticlePublishAction
ArticleController@unpublish   → ArticleUnpublishAction

// Good: the operation is its own resource with standard verbs
ArticlePublishController@store    → ArticlePublishStoreAction
ArticlePublishController@destroy  → ArticlePublishDestroyAction
```

- Reads (`index`, `show`) on a sub-resource go through the repository with filters — no read Actions.
- File and directory names follow the same mapping (e.g., `application/api/articles/controllers/article_publish_controller`, `domain/articles/actions/article_publish_store_action`).

---

## 4. "Accept Only What We Can Process" Validation

Validate everything knowable at the request boundary before control enters the controller body:

1. **Shape & types**: required fields, formats, lengths, ranges, enums.
2. **Authorization**: caller identity, role/permission checks, and resource ownership.
3. **Database & context preconditions**: referenced foreign records exist, uniqueness constraints hold, and the target entity is in a valid state for the requested transition.

### Resulting Flow

- Controllers execute a **single happy path** with no defensive error branching or redundant null-checks.
- Domain Actions assume inputs are valid and only guard **true concurrency invariants** (e.g., optimistic locking, unique-key race conditions, or conditional atomic updates inside a transaction).

---

## 5. Standard JSON API Envelope & Status Codes

Every JSON API endpoint returns a single consistent envelope:

```json
{
  "success": true,
  "message": "Order created",
  "data": { "id": 42, "status": "pending" }
}
```

Contract shape: `{"success": bool, "message": str, "data": T | null}`.

### Response Rules

- **Typed response resources are the single source of truth** for serialization. Never assemble response payloads as inline ad-hoc dicts/objects in controllers.
- **Use accurate HTTP status codes**:
  - `200 OK`: successful reads, updates, and synchronous operations.
  - `201 Created`: new resource persisted.
  - `202 Accepted`: asynchronous work queued.
  - `400` / `401` / `403` / `404` / `409`: client and domain errors matching semantics.
  - `422 Unprocessable Entity`: validation failures with structured field errors in `data`.
  - `5xx`: unexpected server errors with a sanitized message (`"Something went wrong"`) and `data: null` — never leak stack traces, SQL, or internal hostnames.
- **No `204 No Content` and no `3xx` redirects** on JSON APIs — always return the JSON envelope.
- **Never return `success: false` with a `2xx` status code.**

---

## 6. Decision Records & Multi-Client Contracts

- **Record architectural decisions in ADRs** (e.g., `docs/adr/NNNN-<decision>.md`) capturing context, decision, alternatives considered, and consequences.
- **Amend rather than duplicate**: when an earlier decision evolves, append a dated amendment entry to the existing ADR instead of creating a conflicting second document.
- **Synchronize multi-client contracts**: when an API contract changes across web, mobile, SDKs, or internal services, update all callers in the same PR — or use an explicit expand-and-contract rollout when clients cannot deploy atomically.
