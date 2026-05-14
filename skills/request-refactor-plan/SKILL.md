---
name: request-refactor-plan
description: Creates a detailed, safe refactor plan by interviewing the user, validating assumptions against the repo, splitting work into tiny working commits, then filing the plan as a GitHub issue. Use when the user wants to plan a refactor, create a refactoring RFC, or break a refactor into incremental steps.
---

## request-refactor-plan

Create a refactor request as a durable GitHub issue: clarify the developer’s problem, validate the current codebase reality, decide scope and testing strategy, then produce an incremental plan of tiny commits that keep the codebase working.

### Workflow

#### 1) Get a detailed problem statement (developer POV)

Ask for a long, detailed description:

- what’s painful today (symptoms)
- why it matters (impact, frequency, risk)
- what “done” looks like (measurable outcomes)
- any ideas they already have

#### 2) Verify current state in the repo

Explore enough to:

- confirm/deny key assertions
- identify the relevant module boundaries (by responsibility, not file paths)
- find prior art and conventions (APIs, data models, error handling, testing style)

#### 3) Present options and trade-offs

Ask whether they’ve considered alternatives, then present additional options (including “do nothing” / minimal change) and key trade-offs (risk, complexity, rollout, reversibility).

#### 4) Interview for implementation details

Do a thorough implementation interview (see `REFERENCE.md`) to lock down:

- exact scope boundaries (in/out)
- interfaces and contracts to change (in words)
- rollout/migration constraints
- observability and safety requirements

#### 5) Check test coverage and align on testing plan

Look for tests in the relevant area. If coverage is thin, ask what they want for:

- tests that cover **external behavior** (not implementation details)
- smoke tests / golden files / fixture strategy (as appropriate)
- rollout verification plan

#### 6) Produce a “tiny commits” refactor plan

Break the refactor into the smallest steps possible so each commit:

- keeps the program working
- is easy to review
- reduces risk via incremental changes (Fowler-style refactoring)

#### 7) File a GitHub issue

Create a GitHub issue using the template in `REFERENCE.md` (no file paths or code snippets). Use `gh issue create` with a heredoc for the body.

