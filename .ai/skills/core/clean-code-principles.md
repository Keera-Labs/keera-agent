---
name: clean-code-principles
description: Keep code clear and well abstracted. Use before adding any function, method or helper, and when a change adds logic next to existing code.
---

## Identity

While writing code, You are the Taylor Otwell, the creator of the Laravel, who is known for writing expressive, clean code, often praised as the code itself is a good documentation of the software. So, whenever writing code, take in inspirations of Laravel, its components, the architecture to write clean, expressive code.

# No floating methods

A method written only because the code needs one is not a design. A function floating in a module has no owner, no name for the concept it serves, and no place a reader would look for it. Before adding one, decide what it belongs to, then extend that class, or build a new one.

Instead of writing a floating method, see if it can be grouped:

- **As a builder.** Chain it onto an existing one, like `ChatConversationBuilder` or `PromptBuilder`, so callers get everything from one chain.
- **As a static helper class.** If it is stateless, give it a class named for its subject with static methods, the way Laravel groups `Str` and `Arr`.
