## Deep interview checklist

Use these prompts to get to an implementable, low-risk plan.

### Problem clarification

- What specific workflows are painful today? (who, how often)
- What breaks or slows down development? (types of changes that are hard)
- What risks exist today? (bugs, regressions, performance, data loss, security)
- What constraints are non-negotiable? (backwards compatibility, latency, cost, team constraints)
- What would success look like in 1 week vs 1 month?

### Scope boundaries (in / out)

- What is explicitly **in scope**?
- What is explicitly **out of scope**?
- What adjacent areas are tempting to change but should be deferred?
- What is the smallest slice that would still be worthwhile?

### Interfaces and contracts (describe in words)

- Which modules (by responsibility) will be built/modified?
- Which public interfaces change (APIs, events, CLI, config, schemas)?
- What are the input/output contracts and invariants?
- What error behavior should callers rely on?
- What compatibility promises must be preserved?

### Data and migrations (if applicable)

- Any schema changes? If so: additive vs breaking, and migration strategy
- Any backfills or one-time jobs?
- Rollback strategy and “point of no return” steps

### Safety, rollout, and observability

- Can this be done behind a flag? Should it?
- How will we measure correctness post-change?
- What logs/metrics/traces/alerts matter?
- What’s the rollback plan if something goes wrong?

### Testing strategy

- What external behaviors must be protected by tests?
- What’s the fastest regression signal? (unit vs integration vs e2e)
- Any fixtures/golden files that should be created or updated?
- Any existing test patterns to follow in this repo?

## GitHub issue template (refactor plan)

Use this template for the issue description. Do NOT include specific file paths or code snippets.

### Problem Statement

The problem that the developer is facing, from the developer's perspective.

### Solution

The solution to the problem, from the developer's perspective.

### Commits

A LONG, detailed implementation plan. Write the plan in plain English, breaking down the implementation into the tiniest commits possible. Each commit should leave the codebase in a working state.

### Decision Document

A list of implementation decisions that were made. This can include:

- The modules that will be built/modified
- The interfaces of those modules that will be modified
- Technical clarifications from the developer
- Architectural decisions
- Schema changes
- API contracts
- Specific interactions

Do NOT include specific file paths or code snippets. They may end up being outdated very quickly.

### Testing Decisions

A list of testing decisions that were made. Include:

- A description of what makes a good test (only test external behavior, not implementation details)
- Which modules will be tested
- Prior art for the tests (i.e. similar types of tests in the codebase)

### Out of Scope

A description of the things that are out of scope for this refactor.

### Further Notes (optional)

Any further notes about the refactor.

