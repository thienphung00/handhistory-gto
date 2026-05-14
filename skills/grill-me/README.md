## What this skill is for

`grill-me` is a structured “design interrogation” skill: it stress-tests a plan by forcing decisions to be made explicitly, in dependency order, with a recommended answer each time.

## What “decision tree” means here

- Start with decisions that **gate** other choices (constraints, scope, success criteria).
- Then resolve choices that **shape the architecture** (interfaces, data boundaries, state, failure modes).
- Only then finalize **implementation details** (libraries, file layout, naming, ergonomics).

## When to explore the codebase instead of asking

Explore when the answer is likely already determined by:

- existing patterns (how auth is done, how config is loaded, error handling conventions)
- existing constraints (supported platforms, dependencies already in use)
- existing interfaces (APIs, schemas, type definitions)

If you explore, report:

- what you found
- how it affects the decision
- then ask the next question (still one at a time)

## Example (mini)

- **Question**: Do we need backward compatibility with the current API clients?
- **Recommendation**: Yes; default to additive changes + versioned endpoints, because client breakage is high-cost and hard to coordinate.
- **If you choose differently**: Plan a coordinated cutover, provide migration docs, and implement strict monitoring/rollback.

