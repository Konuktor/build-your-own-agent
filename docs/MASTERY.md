# Mastery Tracker

Statuses: ⬜ not started · 🔄 in progress · ✅ verified (gate passed) · ⚠️ known limitation

A section is ✅ only after: audit → research → implementation → tests →
failure demos → evals (where measurable) → docs → E2E run → gate commands green.

| Section                          | Audit | Implementation | Tests | Evals | Docs | E2E |
|----------------------------------|-------|----------------|-------|-------|------|-----|
| 00 LLM Fundamentals              | 🔄    | ⬜             | ⬜    | n/a   | ⬜   | ⬜  |
| 01 Tool Calling                  | ⬜    | ⬜             | ⬜    | ⬜    | ⬜   | ⬜  |
| 02 Agent Runtime                 | ⬜    | ⬜             | ⬜    | ⬜    | ⬜   | ⬜  |
| 03 Context Engineering           | ⬜    | ⬜             | ⬜    | ⬜    | ⬜   | ⬜  |
| 04 Coding Agent                  | ⬜    | ⬜             | ⬜    | ⬜    | ⬜   | ⬜  |
| 05 Planning + Verification       | ⬜    | ⬜             | ⬜    | ⬜    | ⬜   | ⬜  |
| 06 Memory                        | ⬜    | ⬜             | ⬜    | ⬜    | ⬜   | ⬜  |
| 07 RAG                           | ⬜    | ⬜             | ⬜    | ⬜    | ⬜   | ⬜  |
| 08 Deep Research                 | ⬜    | ⬜             | ⬜    | ⬜    | ⬜   | ⬜  |
| 09 Browser Agent                 | ⬜    | ⬜             | ⬜    | ⬜    | ⬜   | ⬜  |
| 10 MCP From Scratch              | ⬜    | ⬜             | ⬜    | n/a   | ⬜   | ⬜  |
| 11 Subagents + Handoffs          | ⬜    | ⬜             | ⬜    | ⬜    | ⬜   | ⬜  |
| 12 Parallel Agents               | ⬜    | ⬜             | ⬜    | n/a   | ⬜   | ⬜  |
| 13 Permissions / HITL            | ⬜    | ⬜             | ⬜    | n/a   | ⬜   | ⬜  |
| 14 Tracing + Observability       | ⬜    | ⬜             | ⬜    | n/a   | ⬜   | ⬜  |
| 15 Evaluation Framework          | ⬜    | ⬜             | ⬜    | ⬜    | ⬜   | ⬜  |
| 16 Agent Security                | ⬜    | ⬜             | ⬜    | n/a   | ⬜   | ⬜  |
| 17 Sandboxing                    | ⬜    | ⬜             | ⬜    | n/a   | ⬜   | ⬜  |
| 18 Cost/Latency/Caching/Budgets  | ⬜    | ⬜             | ⬜    | n/a   | ⬜   | ⬜  |
| 19 ReferenceAgent Capstone       | ⬜    | ⬜             | ⬜    | ⬜    | ⬜   | ⬜  |

## Baseline recorded at start of mastery pass

- commit `c6b60aa`
- pytest: 157 passed
- ruff: clean · mypy: clean (42 source files)
- build: sdist+wheel OK · evals: 100% (5 tasks)

## Gate log

(appended per section below)
