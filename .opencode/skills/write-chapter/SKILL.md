---
name: write-chapter
description: Create or extend a course chapter in this repository following the teaching standards (runnable steps, tests, no fake outputs, first-principles mechanisms).
---

# Write a Chapter

Use when adding `chapters/NN-name/` content or a new mechanism to `src/byoa/`.

## Workflow

1. **Scope one mechanism.** A chapter teaches exactly one idea progressively.
   Check `ROADMAP.md` — do not implement 🚧 items silently.
2. **Design the progression** before writing code:
   - `README.md`: what/why → architecture diagram → walkthrough → run
     instructions → expected behavior → failure modes → exercises → next link.
   - `step_01.py … step_NN.py`: each step runs standalone from repo root,
     offline by default, printing its lesson. One idea per step.
   - `final.py`: composes the steps into the chapter artifact.
3. **Implement reusable machinery in `src/byoa/<area>/`**, not inline in
   chapters; steps import it and narrate around it.
4. **Tests in `tests/test_<area>.py`** must cover the demonstrated behavior,
   including failure modes. Deterministic: FakeLLM + fixtures, never network.
5. **Live paths are opt-in flags** (`--live`, `--engine playwright`) and must
   fail with guidance when unconfigured.

## Hard rules

- No invented outputs: run every script you write; paste nothing you have not
  produced.
- Errors-as-observations invariant for any new tool (`ERROR:` strings, never
  raised exceptions crossing the loop boundary).
- Security baseline intact (workspace containment, allow-lists, timeouts).
- Zero runtime dependencies unless the maintainer approves an exception.

## Definition of done

```bash
pytest && ruff check . && mypy
python chapters/NN-name/step_0*.py   # each exits 0
python chapters/NN-name/final.py     # exits 0
```

Update root README chapter table + ROADMAP status + CHANGELOG entry.
