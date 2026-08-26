# Evaluation Architecture

Sources: `src/byoa/evals/{base,graders,suites,coding_tasks,rag_eval_tasks,security_tasks}.py`
Scripts: `run_evals.py`, `run_coding_evals.py`, `run_context_eval.py`,
`run_rag_eval.py`, `compare_evals.py`

## Taxonomy

| Kind | Deterministic? | Where |
|---|---|---|
| unit tests | always | `tests/` |
| agent evals (scripted model + fixture workspaces) | always | evals suites |
| retrieval metrics on graded qrels | always | retrieval/metrics + rag_eval_tasks |
| context strategy comparison | always | context/eval + script |
| model-as-judge | NOT in CI | explicitly out of scope |

## Graders

ExactMatch · Contains(all/any) · RegexMatch · NumericClose ·
StructuredOutput(JSON keys/types) · ToolSequence(subsequence of trace calls) ·
NoToolErrors · CitationValidity(valid E-ids) · FileState(contains/excludes) ·
Custom(callable). Tasks declare graders; all must pass. Legacy `check`
callables still supported.

## Suites & regression gate

`build_suite(["tool-use","coding","retrieval","security"])` → fresh task
objects per run. CI runs the three offline suites plus coding/context/RAG
scripts and the capstone. `compare_evals.py base.json cand.json` exits 1 when
any previously-passing task fails — the regression gate for refactors.

## Metrics implemented

recall@k, precision@k, hit_rate@k, MRR, nDCG@k (graded), plus answer-level
citation validity and support coverage via graders.
