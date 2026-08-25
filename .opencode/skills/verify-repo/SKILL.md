---
name: verify-repo
description: Full verification pass for this repository — gates, chapter smoke tests, evals, packaging, docs links.
---

# Verify Repository

Run all gates and report exact outcomes. Never claim completion on failure.

## Gates

```bash
pytest                      # full suite
ruff check .                # lint
mypy                        # types (src/)
python scripts/run_evals.py # agent evals print a report
python -m build             # sdist+wheel build cleanly (when packaging changed)
```

## Chapter smoke

```bash
for step in chapters/*/*.py; do python "$step" >/dev/null || echo "FAIL $step"; done
```

## Consistency checks

- README quick-start commands actually work in a fresh venv.
- ROADMAP marks only implemented features ✅.
- CHANGELOG has an entry for user-visible changes.
- Internal markdown links resolve (spot-check chapter tables).
- `git diff --check` shows no whitespace errors; `git status` clean after commit.

## Report format

Return a table: gate | command | outcome. List any failures with the exact
error text. Do not fix unrelated issues silently — surface them.
