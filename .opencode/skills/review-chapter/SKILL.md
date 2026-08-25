---
name: review-chapter
description: Review course content against this repository's quality bar — runnable, tested, honest, framework-free, security-preserving.
---

# Review a Chapter

Use before merging changes under `chapters/` or `src/byoa/`.

## Checklist

1. **Runs offline:** execute every `step_*.py` and `final.py` touched, from
   repo root, with no API key. Any failure blocks merge.
2. **Teaches the round trip:** does the prose show MODEL → tool_call → HOST
   validates/executes → observation → MODEL? Flag vocabulary-only explanations.
3. **No fake content:** grep diffs for suspicious claims ("achieves", "%",
   benchmark names). Every number/output must trace to a run in this session.
4. **Failure modes documented:** each mechanism lists what breaks and how the
   design contains it.
5. **Security preserved:** path containment, protected `.env`, shell
   allow-lists/timeouts/sanitized env unchanged or strengthened; otherwise
   SECURITY.md must be updated in the same PR.
6. **Determinism:** no network calls, no sleeps-as-logic, no wall-clock
   assertions in tests; FakeLLM scripts match expected turn counts.
7. **Style:** ruff clean at 100 cols; typed functions in src/; diagrams where
   they help.

## Verdict format

Report PASS/FAIL per item with file:line evidence, then an overall
approve / request-changes decision.
