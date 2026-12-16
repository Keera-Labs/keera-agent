# 002 — Exception Handling Guidelines

**Default: do not catch.** Let exceptions propagate. The framework's global exception handler already turns them into the correct status code, a sanitized message, and a log entry. A `try/catch` that only repeats that work is noise.

---

## 1. Wrong: Catch-and-Return in a Controller

```php
// ❌ Wrong
public function store(OrderStoreRequest $request)
{
    try {
        $order = $this->orderStoreAction->prepare($request->validated())->handle();

        return new OrderResource($order);
    } catch (\Exception $e) {
        Log::error($e->getMessage());

        return response()->json([
            'success' => false,
            'message' => 'Something went wrong',
            'data'    => null,
        ], 500);
    }
}
```

Why this is wrong:

- The framework **already** catches the exception, logs it, and returns a `500` in the standard envelope. This block adds nothing.
- It **hides the real status**: a validation, not-found, or authorization error that should be `422` / `404` / `403` becomes a generic `500`.
- It **loses the stack trace**: `Log::error($e->getMessage())` logs one line instead of the full exception.
- It **duplicates the error envelope** in every controller instead of in one global handler.

```php
// ✅ Right
public function store(OrderStoreRequest $request)
{
    $order = $this->orderStoreAction->prepare($request->validated())->handle();

    return new OrderResource($order);
}
```

The same applies to returning `400` from a catch-all, or catching only to log and re-throw.

```php
// ❌ Wrong: every one of these does nothing the global handler doesn't already do
catch (\Exception $e) { return response()->json([...], 400); }
catch (\Exception $e) { Log::error($e); throw $e; }
catch (\Exception $e) { return null; }
catch (\Exception $e) { throw new \Exception('Failed to create order'); }
```

---

## 2. Signal Errors by Throwing Typed Exceptions

Throw a typed domain exception and let the global handler map it to a status code. Never build error responses by hand.

```php
// ❌ Wrong: HTTP response built inside business logic
if ($order->isShipped()) {
    return response()->json(['success' => false, 'message' => 'Already shipped'], 409);
}

// ✅ Right: domain throws, global handler maps OrderAlreadyShippedException → 409
if ($order->isShipped()) {
    throw new OrderAlreadyShippedException($order);
}
```

The status mapping, the JSON envelope, and `5xx` logging live in **one place**: the global exception handler (`infrastructure/http/`). Expected client errors (`4xx`) are not logged as errors.

---

## 3. When a Catch Is Allowed

A `try/catch` is allowed **only** when the code at that spot does something the global handler cannot. Each allowed catch gets a one-line comment saying why.

### 3.1 Translate a vendor error into a domain error

```php
try {
    $this->stripe->charges->create($payload);
} catch (\Stripe\Exception\CardException $e) {
    // Card declines are a user-facing business outcome, not a server fault.
    throw new PaymentDeclinedException(previous: $e);
}
```

Catch the **specific** vendor exception, keep the original as `previous`, and throw a typed domain exception.

### 3.2 Deliberate fallback

```php
try {
    $preferences = json_decode($user->raw_preferences, flags: JSON_THROW_ON_ERROR);
} catch (\JsonException) {
    // Preferences are optional; malformed legacy data falls back to defaults.
    $preferences = [];
}
```

Only for **optional** data. Never use this to hide a database error or invalid required input.

### 3.3 Cleanup that the language cannot do for you

Prefer `DB::transaction()`, `finally`, `with`, or `defer`. Catch only to undo work in an external system, then re-throw.

```php
$refund = $this->stripe->refunds->create($payload);

try {
    $this->orderRefundStoreAction->prepare($order, $refund->id)->handle();
} catch (\Throwable $e) {
    // Stripe refund already went through; reverse it so money and records stay in sync.
    $this->stripe->refunds->cancel($refund->id);
    throw $e;
}
```

### 3.4 No global handler at that boundary

Streams (SSE / WebSockets) after the response has started, queue workers that must not retry a permanent failure, and CLI / agent tools that must return a structured error. Catch at that boundary, log the full exception, and return a sanitized error.

---

## 4. Checklist for Every Catch

- Does it fit one of the four cases in Section 3? If not, delete it.
- Is it catching the **narrowest** exception type, around the **smallest** block of code?
- Does it keep the original exception (`previous` / `from e`)?
- Does it have a one-line comment explaining why?
- Does anything client-visible avoid leaking SQL, tokens, hostnames, or raw exception text?
