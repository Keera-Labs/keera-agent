# 003 — Comments Guidelines ("Default: No Comments")

Code must explain itself through clear names, small functions, and obvious structure. Comments are **prohibited by default** and allowed only when they record something the code cannot express.

---

## 1. Default Rule

- **Do not write comments.** If code needs a comment to be understood, rewrite the code instead: rename the variable, extract a well-named function, introduce a typed value object, or simplify the control flow.
- **Never restate what the code does** (`// increment counter`, `# loop over users`, `/** Get the user */`).
- **No commented-out code.** Delete it; version control keeps the history.
- **No section-divider, banner, or changelog comments** (`// ===== Helpers =====`, `// Added by X on 2024-01-01`).
- **No boilerplate docblocks** that only repeat names and types already visible in the signature.
- **No `TODO` / `FIXME` comments** without a linked ticket; track pending work in the issue tracker instead.

---

## 2. When a Comment Is Allowed

A comment is permitted **only** when it captures *why* something is done in a way that is not derivable from the code itself:

1. **Decisions**: a deliberate choice that looks wrong or surprising without context (e.g., why a catch block exists, why a slower algorithm was chosen, why a check is intentionally skipped). Link the ADR or ticket when one exists.
2. **Conventions and flows**: a non-obvious convention, ordering requirement, or cross-system flow the reader must respect (e.g., "must run before the payment webhook is acknowledged", "vendor API requires fields in this order").
3. **External constraints**: workarounds for framework, vendor, or platform bugs and limitations — reference the upstream issue or documentation.

---

## 3. How to Write an Allowed Comment

- Keep it to **one concise line** where possible, placed directly above the code it explains.
- State the **why**, never the *what*.
- Reference the source of the decision (ADR, ticket, upstream issue URL) instead of re-explaining it.
- Delete or update the comment in the same change when the decision or constraint no longer applies — a stale comment is worse than none.

```text
// Bad: restates the code
// Check if the order is paid
if order.is_paid() { ... }

// Good: records a decision the code cannot express
// Stripe retries webhooks for 72h; ack first, then process to avoid duplicate charges (ADR-0012).
acknowledge(webhook)
```

---

## 4. Review Checklist

- Every comment in the diff falls into one of the allowed categories in Section 2.
- No comment could be removed by renaming or extracting code.
- No commented-out code, banners, or untracked `TODO`s are introduced.
