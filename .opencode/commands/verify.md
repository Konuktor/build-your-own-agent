---
description: Run the full verification gauntlet and report gate outcomes
---

Execute .opencode/skills/verify-repo/SKILL.md end to end:

1. pytest, ruff check, mypy, python scripts/run_evals.py
2. Chapter smoke loop over chapters/**/*.py
3. Consistency checks (ROADMAP ✅ vs reality, CHANGELOG freshness,
   git diff --check)
4. Print the gate table with exact commands and outcomes; list failures with
   full error text before attempting any fix.
