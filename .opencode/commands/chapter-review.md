---
description: Review a chapter (or set of files) against the repository quality bar
---

Run the review-chapter skill on $ARGUMENTS (default: uncommitted changes).

Steps:
1. `git status --short` and `git diff --stat` to scope the review.
2. Load `.opencode/skills/review-chapter/SKILL.md` and execute its checklist.
3. Execute every touched chapter script offline from repo root.
4. Report PASS/FAIL per checklist item with file:line evidence, then an
   overall approve / request-changes verdict.
