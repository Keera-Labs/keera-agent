# 002 — Exception Handling Guidelines

**Default: do not catch.** Let exceptions propagate. `FastAPIProvider` wires `app.exception_manager` (`HTTPExceptionHandler` and `ValidationExceptionHandler`) as the global exception handler, turning exceptions into the right status code, a sanitized response, and a `5xx` log entry. A `try/except` that only repeats that work is noise.

---

## 1. Wrong: Catch-and-Return in a Controller

```python
from fastapi.responses import JSONResponse
from fastapi_startkit.logging.logger import Log

# ❌ Wrong
async def store(request: OrderStoreRequest):
    try:
        order = await OrderStoreAction.prepare(request.model_dump()).handle()
        return OrderResource(order)
    except Exception as exc:
        Log.error(str(exc))
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "message": "Something went wrong",
                "data": None,
            },
        )
```

Why this is wrong:

- The framework **already** catches the exception in `app.exception_manager`, logs it via `HTTPExceptionHandler`, and returns a sanitized `500` response. This block adds nothing.
- It **hides the real status**: a `ValidationException`, `ModelNotFoundException`, or `AuthorizationException` that should be `422` / `404` / `403` becomes a generic `500`.
- It **loses the stack trace**: `Log.error(str(exc))` logs one line instead of the full exception and traceback.
- It **duplicates the error envelope** in every controller instead of in one global handler.

```python
# ✅ Right
async def store(request: OrderStoreRequest):
    order = await OrderStoreAction.prepare(request.model_dump()).handle()
    return OrderResource(order)
```

The same applies to returning `400` from a catch-all, or catching only to log and re-raise.

```python
# ❌ Wrong: every one of these does nothing the global handler doesn't already do
except Exception:
    return JSONResponse(status_code=400, content={"success": False, "message": "Bad request", "data": None})

except Exception as exc:
    Log.error(str(exc))
    raise

except Exception:
    return None

except Exception:
    raise Exception("Failed to create order")
```

---

## 2. Signal Errors by Raising Typed Exceptions

Raise a typed domain exception and let the global handler map it to a status code. Never build error responses by hand inside business logic.

```python
# ❌ Wrong: HTTP response built inside business logic
if order.is_shipped():
    return JSONResponse(
        status_code=409,
        content={"success": False, "message": "Already shipped", "data": None},
    )

# ✅ Right: domain raises, global handler maps OrderAlreadyShippedException → 409
if order.is_shipped():
    raise OrderAlreadyShippedException(order)
```

Register domain exception renderers in **one place** (`infrastructure/http/`) via `app.exception_manager.register_render(...)` (or `register_handler(...)`). The status mapping, JSON envelope, and `5xx` logging live there. Expected client errors (`4xx`) are not reported as server errors by `HTTPExceptionHandler`.

---

## 3. When a Catch Is Allowed

A `try/except` is allowed **only** when the code at that spot does something the global handler cannot. Each allowed catch gets a one-line comment saying why.

### 3.1 Translate a vendor error into a domain error

```python
try:
    await self.stripe.create_charge(payload)
except stripe.CardError as exc:
    # Card declines are a user-facing business outcome, not a server fault.
    raise PaymentDeclinedException() from exc
```

Catch the **specific** vendor exception, chain the original with `from exc`, and raise a typed domain exception.

### 3.2 Deliberate fallback

```python
try:
    preferences = json.loads(user.raw_preferences)
except json.JSONDecodeError:
    # Preferences are optional; malformed legacy data falls back to defaults.
    preferences = {}
```

Only for **optional** data. Never use this to hide a database error or invalid required input.

### 3.3 Cleanup that the language cannot do for you

Prefer `async with DB.connection().transaction():`, `try/finally`, or `with` / `async with` context managers. Catch only to undo work in an external system, then re-raise with a bare `raise`.

```python
refund = await self.stripe.create_refund(payload)

try:
    await OrderRefundStoreAction.prepare(order, refund.id).handle()
except Exception:
    # Stripe refund already went through; reverse it so money and records stay in sync.
    await self.stripe.cancel_refund(refund.id)
    raise
```

### 3.4 No global handler at that boundary

Streams (SSE / WebSockets) after the response has started, queue workers that must not retry a permanent failure, and CLI / agent tools that must return a structured error. Catch at that boundary, log the full exception, and return a sanitized error.

---

## 4. Checklist for Every Catch

- Does it fit one of the four cases in Section 3? If not, delete it.
- Is it catching the **narrowest** exception type, around the **smallest** block of code?
- Does it keep the original exception (`from exc`, or bare `raise` when re-raising)?
- Does it have a one-line comment explaining why?
- Does anything client-visible avoid leaking SQL, tokens, hostnames, or raw exception text?
