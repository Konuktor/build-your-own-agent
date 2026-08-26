---
description: Run eval suites and report results with the regression gate
---

1. Execute: python scripts/run_evals.py --suite tool-use --suite retrieval --suite security
2. Execute: python scripts/run_coding_evals.py
3. Execute: python scripts/run_context_eval.py and scripts/run_rag_eval.py (quote ONLY freshly generated tables)
4. If a baseline JSON exists, run compare_evals.py against it; exit 1 = regressions present.
5. Report per-suite success rates + any regression list verbatim.
