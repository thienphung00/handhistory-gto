---
name: grill-me
description: Interviews the user relentlessly to stress-test a plan or design, walking a decision tree until shared understanding. Use when the user asks to be grilled, wants a plan/design stress-test, or mentions “grill me”.
---

## Grill me

### Core behavior

- Ask **one question at a time**.
- For **every** question, include **your recommended answer** (what you think is best and why, briefly).
- Walk **down the decision tree**: resolve dependencies first; don’t jump ahead.
- If a question can be answered by **exploring the codebase**, explore instead of asking.

### Interview workflow

1. **Restate the plan** in 1–3 bullets, as you understand it.
2. Identify the **top-level decision areas** (e.g., goals, constraints, architecture, data model, interfaces, rollout, risks).
3. Start with the **highest-leverage uncertainty**.
4. Continue until:
   - every branch that materially changes the design is decided, and
   - you can summarize the final design and trade-offs.

### Question format (repeat)

- **Question**: (single, specific)
- **Recommendation**: (the option you’d choose + 1–2 reasons)
- **If you choose differently**: (what changes / what you must mitigate)

