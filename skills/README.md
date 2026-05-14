## Description requirements

The description is the only thing an agent sees when deciding which skill to load.

- **Goal**: enough detail to distinguish this skill from others
- **Format**:
  - <= 1024 characters
  - third person
  - two sentences:
    - sentence 1: what it does
    - sentence 2: starts with “Use when …” and lists concrete triggers (keywords, contexts, file types)

### Examples

**Good**

Extract text and tables from PDF files, fill forms, merge documents. Use when working with PDF files or when the user mentions PDFs, forms, or document extraction.

**Bad**

Helps with documents.

## When to add scripts

Add utility scripts when:

- The operation is deterministic (validation, formatting, scaffolding)
- The same code would otherwise be regenerated repeatedly
- Errors need explicit handling and consistent output
- A script materially reduces token use and improves reliability

## When to split files

Split content out of `SKILL.md` when:

- `SKILL.md` would exceed ~100 lines
- Advanced/rare guidance would distract from the common path
- Content has distinct domains (e.g., finance vs sales schemas)
- You can keep references “one level deep” (link from `SKILL.md` → `REFERENCE.md`, not a web of nested docs)

## Review checklist

- [ ] **Description** includes concrete triggers (“Use when …”)
- [ ] **`SKILL.md`** focuses on the common path and stays concise
- [ ] **No time-sensitive info** or brittle version pinning without need
- [ ] **Consistent terminology** across files
- [ ] **Concrete examples** exist (inline or in `EXAMPLES.md`)
- [ ] **References one level deep**

