## Add deterministic eval cases for under-covered behaviors

**Problem**: The suite covers core loops well but under-covers: multi-tool
turn ordering under failure, context strategy interaction with budget
guards, browser stale-ref recovery paths.

**Scope**: Add 3–5 TaskSpec-style cases using existing graders
(ToolSequence, NoToolErrors) — no new framework code.

**Definition of done**: new tasks in byoa/evals/suites.py registry; each
asserts end-state via graders; suites still 100% green.

**Files**: `src/byoa/evals/tasks.py` (or new module), `suites.py`.
