# Mastery Tracker

Statuses: ⬜ not started · 🔄 in progress · ✅ verified (gate passed) · ⚠️ known limitation

A section is ✅ only after: audit → research → implementation → tests →
failure demos → evals (where measurable) → docs → E2E run → gate commands green.

| Section                          | Audit | Implementation | Tests | Evals | Docs | E2E |
|----------------------------------|-------|----------------|-------|-------|------|-----|
| 00 LLM Fundamentals              | ✅    | ✅             | ✅    | n/a   | ✅   | ✅  |
| 01 Tool Calling                  | ✅    | ✅             | ✅    | ⚠️    | ✅   | ✅  |
| 02 Agent Runtime                 | ✅    | ✅             | ✅    | ⚠️    | ✅   | ✅  |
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

### S00 LLM Fundamentals — PASS
- Added: errors taxonomy (7 typed errors + retryability predicate),
  RetryPolicy/run_with_retries with injected sleep, StreamEvent protocol
  (text_delta/tool_call_delta/finish) incl. tool-arg fragment accumulation,
  Capabilities model, FakeLLM error injection + ScriptedStream + usage totals,
  finish_reason + raw metadata on LLMResponse, Retry-After parsing.
- Failure demos: step_04 (taxonomy + bounded retry), malformed SSE /
  disconnect / timeout tests.
- Gate: tests/test_llm_gate.py — user → 429 → retry → tool call → registry
  execution → observation → final; usage 42in/10out asserted.
- pytest/ruff/mypy green after section.

(appended per section below)

### S01 Tool Calling — PASS
- Added: ToolResult(kind) taxonomy (7 kinds), execute_result/execute_many
  (ThreadPool, order-preserving, barrier-proven overlap), name validation
  ([a-zA-Z0-9_-]{1,64}), annotations metadata, documented schema subset
  (+maxLength/min-max/minItems/maxItems), loop integration for multi-call turns.
- Evals: deferred to Section 15 framework (marked ⚠️ here; tool-sequence
  grader arrives there).
- Gate: pytest/ruff/mypy green; chapter step_04 runs concurrently+ordered.

### S02 Agent Runtime — PASS
- Added: RunLimits (max_tool_calls, wall_time_s, max_consecutive_tool_errors,
  repeat_window), should_cancel hook, injected clock, distinct stop_reasons
  (completed/max_turns/max_tool_calls/time_budget/error_budget/
  repetition_detected/cancelled), mid-batch cap with NOTICE observation.
- Failure demos: final.py --failure-mode repetition|error_budget (run live);
  guard tests incl. thread-based cancellation and injected-clock time budget.
- Evals: deferred to Section 15 (runtime metrics recorded there).
- Gate: pytest/ruff/mypy green.
