# 004 — Repositories, Query Builder & Resources Guidelines

These guidelines define how read queries, caching, composable filtering, sparse fieldsets, and typed JSON:API resource responses are structured across domains. All examples follow the reference `examples/blog` application in `fastapi-startkit-repository`.

---

## 1. Domain Repository Layout & Automatic Caching

Every domain entity exposes a read-only repository at:

```text
domain/<domain>/repositories/<entity>_repository.py
```

For example:

```python
from domain.posts.repositories.post_repository import PostRepository
from domain.users.repositories.user_repository import UserRepository
from domain.comments.repositories.comment_repository import CommentRepository
```

### Models & Relationships

Declare ORM relationships on domain models under `domain/<domain>/models/<entity>.py` using `BelongsTo` / `HasMany` so repositories can eager-load includes and automatically track related models for cache invalidation:

```python
from datetime import datetime

from fastapi_startkit.masoniteorm import BelongsTo, HasMany, Model

from domain.comments.models.comment import Comment
from domain.users.models.user import User


class Post(Model):
    __table__ = "posts"

    user_id: int
    title: str
    status: str
    views: int
    archived_at: datetime | None

    user = BelongsTo[User](local_key="user_id", foreign_key="id")
    comments = HasMany[Comment](local_key="id", foreign_key="post_id")
```

### Automatic Caching with `CacheRepository`

Inherit from `CacheRepository[Model]` (or `Repository[Model]` when caching is not needed) to enable transparent query and model caching (inspired by [laravel-model-caching](https://github.com/mike-bronner/laravel-model-caching)):

```python
from domain.posts.models.post import Post
from fastapi_startkit_repository import CacheRepository


class PostRepository(CacheRepository[Post]):
    model = Post
```

`Repository` and `CacheRepository` resolve the underlying model in four ways:

- **Explicit `model` attribute with generic type argument** (recommended): `class PostRepository(CacheRepository[Post]): model = Post` (or `class PostRepository(CacheRepository): model = Post`)
- **Generic type argument only**: `class PostRepository(CacheRepository[Post]): pass`
- **Naming convention**: `PostRepository` resolves `Post` from the same module or a sibling `models` package (`class PostRepository(CacheRepository): pass`)
- **Custom `query()` override**: override `def query(self) -> QueryBuilder[Post]:` when a repository needs a default scope or join

```python
from fastapi_startkit.masoniteorm.models.builder import QueryBuilder
from fastapi_startkit_repository import CacheRepository

from domain.posts.models.post import Post


class PublishedPostRepository(CacheRepository[Post]):
    model = Post

    def query(self) -> QueryBuilder[Post]:
        return Post.query().where("status", "published")
```

### Cache & Application Bootstrap Configuration

Configure cache settings in `config/cache.py` (`CacheConfig`) and register `DatabaseProvider`, `RedisProvider`, `CacheProvider`, and `FastAPIProvider` in `bootstrap/application.py`:

```python
from dataclasses import dataclass

from fastapi_startkit.cache import CacheConfig as BaseCacheConfig
from fastapi_startkit.environment import env


@dataclass
class CacheConfig(BaseCacheConfig):
    default: str = env("CACHE_STORE", "array")
    prefix: str = env("CACHE_PREFIX", "blog")
    ttl: float = env("CACHE_TTL", 60.0)
```

```python
from pathlib import Path

from config.cache import CacheConfig
from config.database import DatabaseConfig
from config.fastapi import FastAPIConfig
from fastapi_startkit import Application
from fastapi_startkit.cache import CacheProvider
from fastapi_startkit.fastapi import FastAPIProvider
from fastapi_startkit.masoniteorm import DatabaseProvider
from fastapi_startkit.redis import RedisProvider
from routes.api import router as api_router

app = Application(
    base_path=Path(__file__).resolve().parent.parent,
    providers=[
        (DatabaseProvider, DatabaseConfig),
        RedisProvider,
        (CacheProvider, CacheConfig),
        (FastAPIProvider, FastAPIConfig),
    ],
)

app.include_router(api_router.router)
```

`CacheRepository` resolves its default or named store natively from `fastapi_startkit`'s `CacheManager` (via `Container`, `.with_manager(...)`, or `.with_store("redis")`). Never pass raw Redis client instances into repositories.

### Automatic Cache Invalidation & Controls

`CacheRepository` automatically attaches Masonite ORM observers (`created`, `updated`, `deleted`) and per-model cache tags covering both the primary model and any eager-loaded (`with_(...)`) or client-included (`?include=user,comments.user`) related models. Invalidation works across both `ArrayStore` (including `TaggedStore`) and `RedisStore`, resolved natively through `CacheManager`. For example, creating a `Comment` automatically invalidates cached `CommentRepository` queries as well as cached `PostRepository` queries that included `comments`.

When raw SQL, bulk updates, or custom cache policies require explicit control, use the built-in escape hatches and invalidation helpers:

| Method | Purpose |
| --- | --- |
| `with_manager(manager, store=None)` / `with_store(store)` | Bind a `CacheManager` or select a named store (e.g., `"redis"`) / custom `Store` on the query chain. |
| `with_ttl(ttl)` / `with_prefix(prefix)` / `with_tags(*tags)` | Override TTL, key prefix, or attach custom cache tags on the query chain. |
| `without_cache()` / `with_cache(enabled=True)` | Bypass or re-enable caching for a single query chain. |
| `without_auto_invalidation()` / `with_auto_invalidation(enabled=True)` | Disable or re-enable observer-based automatic cache invalidation on a repository instance. |
| `await CacheRepository.invalidate_model(*models)` | Manually invalidate all cached entries tagged with one or more model classes (e.g., after bulk SQL writes). |
| `await repo.invalidate(*tags)` | Invalidate specific manual tags, or flush the repository's cache scope when called with no tags. |
| `await repo.forget(key, request=...)` | Evict a single cache key (pass `request` when included relations contribute to the key's tags). |
| `await repo.flush()` | Flush all cached entries for the repository's store/tag scope. |

```python
from domain.comments.models.comment import Comment
from domain.posts.models.post import Post
from domain.posts.repositories.post_repository import PostRepository
from fastapi_startkit_repository import CacheRepository, QueryRequest


async def refresh_posts(query_request: QueryRequest, cache_key: str) -> None:
    repo = PostRepository().with_store("redis")
    await repo.without_auto_invalidation().get()

    await CacheRepository.invalidate_model(Post, Comment)
    await repo.invalidate("posts:featured")
    await repo.forget(cache_key, request=query_request)
    await repo.flush()
```

Rules:

- **Repositories are read-only** (see `001-architecture.md` CQRS-lite): repositories own querying, filtering, sorting, includes, sparse fieldsets, pagination, and caching. Mutations live in single-purpose domain Actions (e.g., `PostStoreAction`, `PostUpdateAction`, `PostDestroyAction`).
- **Configure cache and Redis in config, never in repositories**: declare cache settings in `config/cache.py` (`CacheConfig`), register `RedisProvider` and `CacheProvider` in `bootstrap/application.py`, and let `CacheRepository` resolve stores from `CacheManager` — never pass raw Redis client instances into repositories.
- **Caching is automatic at the repository layer**: `CacheRepository` keys cached results by model, query clauses, filters, sorts, includes, and pagination parameters, and automatically invalidates tagged entries on ORM writes (`created`, `updated`, `deleted`) for primary and related models.
- **Never cache manually inside controllers**: keep cache concerns encapsulated in `CacheRepository`.

---

## 2. Fluent Query Builder API

Repositories expose a fluent query builder modeled on [Spatie Laravel Query Builder v7](https://spatie.be/docs/laravel-query-builder/v7/features/filtering#content-nullable-filter). Every client-facing filter, field, include, and sort must be explicitly allowlisted.

```python
from domain.posts.actions.post_destroy_action import PostDestroyAction
from domain.posts.actions.post_store_action import PostStoreAction
from domain.posts.actions.post_update_action import PostUpdateAction
from domain.posts.filters.post_filter import PostScopes, PublishedOnlyFilter
from domain.posts.repositories.post_repository import PostRepository
from fastapi import Depends, Response
from fastapi_startkit.validation import Validated

from application.api.posts.requests.post_store_request import PostStoreRequest
from application.api.posts.requests.post_update_request import PostUpdateRequest
from application.api.posts.resources.post_resource import PostResource
from fastapi_startkit_repository import (
    Filter,
    FilterOperator,
    QueryRequest,
    ResourceCollectionDocument,
    ResourceDocument,
)


async def index(
    query_request: QueryRequest = Depends(),
) -> ResourceCollectionDocument[PostResource]:
    return await (
        PostRepository()
        .for_request(query_request)
        .allowed_filters(
            Filter.exact("status"),
            Filter.exact("user_id"),
            Filter.partial("title"),
            Filter.operator("views", FilterOperator.GREATER_THAN_OR_EQUAL),
            Filter.call("popular", PostScopes.popular),
            Filter.custom("published_only", PublishedOnlyFilter()),
            Filter.nullable("archived_at"),
        )
        .allowed_sorts("id", "title", "views")
        .default_sort("-views")
        .allowed_includes("user", "comments", "comments.user")
        .allowed_fields(
            "id",
            "user_id",
            "title",
            "status",
            "views",
            "archived_at",
            "users.id",
            "users.name",
            "users.email",
            "comments.id",
            "comments.body",
            "comments.post_id",
        )
        .transform(PostResource)
        .paginate()
    )


async def show(
    post: int,
    query_request: QueryRequest = Depends(),
) -> ResourceDocument[PostResource]:
    return await (
        PostRepository()
        .for_request(query_request)
        .allowed_includes("user", "comments", "comments.user")
        .allowed_fields(
            "id",
            "user_id",
            "title",
            "status",
            "views",
            "archived_at",
            "users.id",
            "users.name",
            "users.email",
            "comments.id",
            "comments.body",
            "comments.post_id",
        )
        .transform(PostResource)
        .find_or_fail(post)
    )


async def store(
    payload: Validated[PostStoreRequest],
    response: Response,
) -> ResourceDocument[PostResource]:
    created = await PostStoreAction.prepare(payload).handle()
    response.status_code = 201
    return PostResource.from_model(created)


async def update(
    post: int,
    payload: PostUpdateRequest,
) -> ResourceDocument[PostResource]:
    updated = await PostUpdateAction.prepare(post, payload).handle()
    return PostResource.from_model(updated)


async def destroy(
    post: int,
) -> ResourceDocument[PostResource]:
    deleted = await PostDestroyAction.prepare(post).handle()
    return PostResource.from_model(deleted)
```

### Allowlist & Execution Methods

| Method | Purpose |
| --- | --- |
| `for_request(query_request)` | Bind the `QueryRequest` once on the repository chain (alternatively pass `request=query_request` to terminal methods). |
| `allowed_filters(...)` | Whitelist query filters (`Filter.exact`, `Filter.partial`, `Filter.operator`, `Filter.call`, `Filter.nullable`, `Filter.custom`). Unlisted filters raise `InvalidFilterQuery`. |
| `allowed_fields(...)` | Whitelist selectable columns for sparse fieldsets (e.g., `"title"`, `"users.name"`, `"comments.body"`). Unlisted fields raise `InvalidFieldQuery`. |
| `allowed_includes(...)` | Whitelist client-requested relationships (including nested dot paths such as `"comments.user"`). Unlisted includes raise `InvalidIncludeQuery`. |
| `allowed_sorts(...)` | Whitelist sortable columns (variadic strings or a sequence); a leading `-` sorts descending. Unlisted sorts raise `InvalidSortQuery`. |
| `default_sort(...)` | Fallback sort applied when the client does not pass a `sort` parameter (e.g., `"-views"`). |
| `with_(...)` | Unconditionally eager-load relationships required by the endpoint to prevent N+1 queries. |
| `transform(Resource)` | Bind the typed `JsonResource` / `Resource` class used to serialize each record. |
| `paginate()` / `find_or_fail(id)` / `get()` / `first()` / `find(id)` / `count()` | Execute the query against the bound `QueryRequest` and return typed results (raises `ModelNotFoundException` on `find_or_fail` miss). |

Invalid query parameters (unlisted filters, fields, includes, or sorts) and `ModelNotFoundException` are handled automatically by the framework's global exception handler (see `002-exception-handling.md`) — do not register manual handlers for them.

### Built-in & Custom Filters

- `Filter.exact("status")` — exact equality match on the column.
- `Filter.partial("title")` — substring `LIKE` match on the column.
- `Filter.operator("views", FilterOperator.GREATER_THAN_OR_EQUAL)` — comparison filter using `FilterOperator` (`EQUAL`, `NOT_EQUAL`, `GREATER_THAN`, `GREATER_THAN_OR_EQUAL`, `LESS_THAN`, `LESS_THAN_OR_EQUAL`, `DYNAMIC`).
- `Filter.call("popular", PostScopes.popular)` — callable receiving `(query, value, property)` and returning the modified `QueryBuilder`.
- `Filter.nullable("archived_at")` — filters for `IS NULL` or `IS NOT NULL` based on the incoming boolean query value (matching Spatie v7 nullable filter semantics).
- **Custom filters**: subclass `Filter` and implement `handle(self, query: QueryBuilder[Any], value: Any, property: str) -> QueryBuilder[Any]` under `domain/<domain>/filters/`:

```python
from typing import Any

from fastapi_startkit.masoniteorm.models.builder import QueryBuilder
from infrastructure.support.booleans import Bool

from fastapi_startkit_repository import Filter


class PostScopes:
    @staticmethod
    def popular(query: QueryBuilder[Any], value: Any, property: str) -> QueryBuilder[Any]:
        if Bool.parse(value):
            return query.where("views", ">=", 100)
        return query.where("views", "<", 100)


class PublishedOnlyFilter(Filter):
    def handle(self, query: QueryBuilder[Any], value: Any, property: str) -> QueryBuilder[Any]:
        if Bool.parse(value):
            return query.where("status", "published")
        return query
```

---

## 3. Typed `QueryRequest` & Sparse Fieldsets

Clients request filters, sorts, sparse fieldsets, includes, and pagination using standard JSON:API query parameters:

```http
GET /posts/1?include=user,comments.user&fields[posts]=id,user_id,title&fields[users]=name
```

```http
GET /posts?filter[status]=published&filter[views]=150&sort=-views&page[number]=1&page[size]=2
```

Import `QueryRequest` (and `QueryField` when constructing requests programmatically) directly from `fastapi_startkit_repository` — never redefine them in application code. Inject `query_request: QueryRequest = Depends()` into FastAPI route handlers:

```python
from domain.posts.repositories.post_repository import PostRepository
from fastapi import Depends

from application.api.posts.resources.post_resource import PostResource
from fastapi_startkit_repository import QueryRequest, ResourceDocument


async def show(
    post: int,
    query_request: QueryRequest = Depends(),
) -> ResourceDocument[PostResource]:
    return await (
        PostRepository()
        .for_request(query_request)
        .allowed_includes("user", "comments.user")
        .allowed_fields("id", "user_id", "title", "users.name")
        .transform(PostResource)
        .find_or_fail(post)
    )
```

For the first request above, `query_request.fields` parses into `QueryField` instances (or you can construct `QueryRequest` programmatically in tests and services):

```python
from fastapi_startkit_repository import QueryField, QueryRequest

query_request = QueryRequest(
    includes=["user", "comments.user"],
    fields=[
        QueryField(name="posts", value=["id", "user_id", "title"]),
        QueryField(name="users", value=["name"]),
    ],
)
```

Rules:

- **Import, never redefine**: always import `QueryRequest` and `QueryField` from `fastapi_startkit_repository` rather than defining custom query models or passing raw `dict` bags.

- **Use `Depends()` injection in controllers**: declare `query_request: QueryRequest = Depends()` directly on FastAPI endpoints so invalid parameters (such as `page=abc`, `page=0`, or `per_page=0`) fail at the request boundary with `422 Unprocessable Entity`.
- **Both pagination query styles are supported**: `QueryRequest` parses both flat (`page=1&per_page=2`) and JSON:API bracket (`page[number]=1&page[size]=2`) pagination parameters.
- **Singular and plural aliases are both supported**: `QueryRequest` accepts both singular and plural field names (`filter`/`filters`, `include`/`includes`, `sort`/`sorts`) and exposes `.filter`, `.include`, and `.sort` properties alongside the plural fields.
- Validate every requested field against `allowed_fields(...)` before building the SQL `SELECT` clause.

---

## 4. Typed Pagination & Document Responses

Import `PaginationResponse`, `PaginationMetaResponse`, `ResourceCollectionDocument`, and `ResourceDocument` directly from `fastapi_startkit_repository` — never redefine them. `paginate()` returns a generic `PaginationResponse[T]` (`data: list[T]` and `meta: PaginationMetaResponse` with `total`, `per_page`, `current_page`, `last_page`) parameterized by the resource class passed to `.transform(...)`.

Choose the controller return annotation based on the wire format you want FastAPI to serialize and document:

- **`ResourceCollectionDocument[PostResource]`**: JSON:API collection envelope (`data` of resource objects, optional `included`, and `meta: PaginationMetaResponse`) — use on JSON:API list endpoints (e.g., `post_controller.index`, `comment_controller.index`).
- **`ResourceDocument[PostResource]`** or **`ResourceDocument[UserResource, UserMeta]`**: single JSON:API resource document (`data`, optional `included`, optional typed `meta`) — use on `show`, `store`, `update`, and `destroy` endpoints.
- **`PaginationResponse[UserResource]`**: flat paginated envelope (`data: list[UserResource]`, `meta: PaginationMetaResponse`) — use when a list endpoint returns flat resource items instead of JSON:API objects (as in `user_controller.index`).

```python
from domain.users.actions.user_store_action import UserStoreAction
from domain.users.repositories.user_repository import UserRepository
from fastapi import Depends, Request, Response

from application.api.users.requests.user_store_request import UserStoreRequest
from application.api.users.resources.user_resource import UserMeta, UserResource
from fastapi_startkit_repository import Filter, PaginationResponse, QueryRequest, ResourceDocument


async def index(
    query_request: QueryRequest = Depends(),
) -> PaginationResponse[UserResource]:
    return await (
        UserRepository()
        .for_request(query_request)
        .allowed_filters(
            Filter.partial("name"),
            Filter.exact("email"),
        )
        .allowed_sorts("id", "name")
        .default_sort("name")
        .transform(UserResource)
        .paginate()
    )


async def show(
    user: int,
    request: Request,
    response: Response,
) -> ResourceDocument[UserResource, UserMeta]:
    record = await UserRepository().transform(UserResource).find_or_fail(user)
    record.with_response(request, response)
    return record


async def store(
    payload: UserStoreRequest,
    request: Request,
    response: Response,
) -> ResourceDocument[UserResource, UserMeta]:
    created = await UserStoreAction.prepare(payload).handle()
    resource = UserResource.from_model(created)
    resource.with_response(request, response)
    response.status_code = 201
    return resource
```

---

## 5. Typed Resources, Hooks & JSON:API

Resources live in `application/api/<feature>/resources/<entity>_resource.py` and act as the single source of truth for response serialization. Inherit from `JsonResource` (also exported as `Resource` from `fastapi_startkit_repository`).

### Resource Definitions & Lifecycle Hooks

```python
from typing import Any

from pydantic import BaseModel

from fastapi_startkit_repository import JsonResource


class UserMeta(BaseModel):
    profile_url: str


class UserResource(JsonResource):
    id: int
    name: str | None = None
    email: str | None = None

    def to_meta(self) -> UserMeta:
        return UserMeta(profile_url=f"/users/{self.id}")

    def with_response(self, request: Any, response: Any) -> None:
        response.headers["X-Resource-Type"] = self.to_type(request)
```

```python
from application.api.users.resources.user_resource import UserResource
from fastapi_startkit_repository import JsonResource


class CommentResource(JsonResource):
    id: int
    post_id: int | None = None
    body: str | None = None
    user: UserResource | None = None
```

```python
from pydantic import computed_field

from application.api.comments.resources.comment_resource import CommentResource
from application.api.users.resources.user_resource import UserResource
from fastapi_startkit_repository import JsonResource


class PostResource(JsonResource):
    id: int
    title: str | None = None
    status: str | None = None
    views: int | None = None
    archived_at: str | None = None
    user: UserResource | None = None
    comments: list[CommentResource] = []

    @computed_field
    @property
    def is_popular(self) -> bool:
        return (self.views or 0) >= 100
```

### Resource Rules & Hooks

- **Zero-`from_model` boilerplate**: `JsonResource` / `Resource` automatically hydrates matching model attributes and typed nested `Resource` / `list[Resource]` fields while safely skipping unloaded ORM relations (zero `LazyLoadingViolation`).
- **Make sparse-selectable fields optional**: when an endpoint supports `fields[...]` sparse fieldsets, type selectable non-ID attributes with defaults (e.g., `title: str | None = None`) so partial `SELECT` queries validate cleanly.
- **Declarative `@computed_field` & `self.model`**: derive computed attributes directly via `@computed_field` (such as `is_popular`). When a computed property needs raw attributes from the underlying ORM instance that are not exposed as resource fields, read them from `self.model` (`PrivateAttr`, preserved across `include()`, `only_fields()`, `ArrayStore`, and `RedisStore`) without needing `Field(exclude=True)` workarounds.
- **Direct hydration on write endpoints**: call `PostResource.from_model(created)` (with optional `**overrides`) after domain Actions return a persisted model.
- `to_meta(self) -> UserMeta`: attaches a typed metadata model to the serialized `ResourceDocument`.
- `with_response(self, request, response) -> None`: customizes HTTP response headers or status code without leaking HTTP concerns into the domain (invoke `resource.with_response(request, response)` in the controller).
- `to_type(self, request=None) -> str` & `to_id(self, request=None) -> str`: default to the pluralized resource name and `str(self.id)`; override only when a custom JSON:API `type` or identifier (such as a UUID) is required.

---

## 6. JSON:API Payloads & Nested Includes

### Single Resource with Nested Includes & Sparse Fieldsets

Request:

```http
GET /posts/1?include=user,comments.user&fields[posts]=id,user_id,title&fields[users]=name
```

Response:

```json
{
  "data": {
    "id": "1",
    "type": "posts",
    "attributes": {
      "title": "Repository Pattern in FastAPI"
    },
    "relationships": {
      "user": {
        "data": { "id": "1", "type": "users" }
      },
      "comments": {
        "data": [
          { "id": "1", "type": "comments" },
          { "id": "2", "type": "comments" }
        ]
      }
    }
  },
  "included": [
    {
      "id": "1",
      "type": "users",
      "attributes": {
        "name": "Ada Lovelace"
      }
    },
    {
      "id": "1",
      "type": "comments",
      "attributes": {
        "post_id": 1,
        "body": "Clear separation of concerns!"
      },
      "relationships": {
        "user": {
          "data": { "id": "2", "type": "users" }
        }
      }
    },
    {
      "id": "2",
      "type": "users",
      "attributes": {
        "name": "Grace Hopper"
      }
    },
    {
      "id": "2",
      "type": "comments",
      "attributes": {
        "post_id": 1,
        "body": "Fast and predictable SQL."
      },
      "relationships": {
        "user": {
          "data": { "id": "3", "type": "users" }
        }
      }
    },
    {
      "id": "3",
      "type": "users",
      "attributes": {
        "name": "Linus Torvalds"
      }
    }
  ]
}
```

### Single Resource with Typed `meta` & Response Hook

Request:

```http
GET /users/1
```

Response (`X-Resource-Type: users`):

```json
{
  "data": {
    "id": "1",
    "type": "users",
    "attributes": {
      "name": "Ada Lovelace",
      "email": "ada@example.com"
    }
  },
  "meta": {
    "profile_url": "/users/1"
  }
}
```

### Paginated JSON:API Collection

Request:

```http
GET /posts?page[number]=1&page[size]=2
```

Response:

```json
{
  "data": [
    {
      "id": "1",
      "type": "posts",
      "attributes": {
        "title": "Repository Pattern in FastAPI",
        "status": "published",
        "views": 250,
        "archived_at": null,
        "is_popular": true
      }
    },
    {
      "id": "2",
      "type": "posts",
      "attributes": {
        "title": "Composable Query Filters",
        "status": "published",
        "views": 180,
        "archived_at": null,
        "is_popular": true
      }
    }
  ],
  "meta": {
    "total": 4,
    "per_page": 2,
    "current_page": 1,
    "last_page": 2
  }
}
```

Rules:

- Deduplicate resources in the top-level `included` array by `(type, id)`.
- Only include relationships explicitly allowlisted via `allowed_includes(...)`.
- Never serialize unloaded relationships implicitly; eager-load requested includes to avoid N+1 queries and `LazyLoadingViolation`.

---

## 7. Automatic OpenAPI Documentation

Because `QueryRequest`, `QueryField`, `ResourceCollectionDocument[R]`, `ResourceDocument[R, M]`, `PaginationResponse[R]`, `PaginationMetaResponse`, `UserMeta`, and every `JsonResource` subclass are strongly typed Pydantic models, FastAPI generates complete OpenAPI 3.x schemas automatically (for example: `PostResourceCollectionDocument`, `PostResourceDocument`, `PostResourceObject`, `PostResourceAttributes` including `is_popular`, `UserResourceObject`, `CommentResourceObject`, `PaginationResponse_UserResource_`, `PaginationMetaResponse`, `UserResourceWithUserMetaDocument`, and `UserMeta`):

- **Annotate every controller handler** with its explicit return type (`-> ResourceCollectionDocument[PostResource]`, `-> ResourceDocument[PostResource]`, `-> ResourceDocument[UserResource, UserMeta]`, or `-> PaginationResponse[UserResource]`) and `QueryRequest = Depends()`.
- **Never return untyped `dict` or raw `JSONResponse` payloads** from resource endpoints — doing so drops response schemas from OpenAPI.
- **Keep metadata typed**: return a Pydantic `BaseModel` (such as `UserMeta`) from `to_meta()` and parameterize `ResourceDocument[UserResource, UserMeta]` so `meta` fields appear in the generated OpenAPI specification.
