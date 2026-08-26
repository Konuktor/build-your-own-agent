---
description: Adversarial review pass mapped to docs/architecture/security.md
---

For every row in docs/architecture/security.md:
1. Locate its attacking test under tests/security/ (or referenced suites).
2. Re-run it in this session; confirm it still fails-if-defense-removed by
   reading the defense code path.
3. Grep for NEW untrusted-content sinks (tool args → fs/shell/exec, retrieved
   text → prompts, memory recall) added since last audit and demand either a
   mechanical guard or an explicit documented boundary.
4. Output a table: threat | test | status(PASS/FAIL/NEW-GAP).
Never approve rows whose defense changed without updating its test.
