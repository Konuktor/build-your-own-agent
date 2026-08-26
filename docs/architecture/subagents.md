# Subagents, Handoffs & Parallelism (Sections 11–12)

Implementation: `src/byoa/agent/subagents.py` (+ `concurrent.futures` in
Section 12's parallel runner) · Tests: `tests/test_subagents.py`,
`tests/test_parallel.py`

## Model

```text
Orchestrator
 ├── delegate("researcher", task)      # sequential step
 ├── as_tool("reviewer") → registry    # agent-as-tool for any loop
 └── run_with_handoffs([...])          # handoff step terminates the run
```

## Rules encoded

1. **Capability scoping** — a child's registry contains only its spec's
   `tool_names`; unknown names fail at spec-build time.
2. **Context isolation** — children receive `task + context` strings only.
   Parent history never crosses (tested with a sentinel).
3. **Provenance** — every delegation appends a `DelegationRecord`
   (agent, input, output, stop_reason, turns, tool_errors, trace).
4. **Handoff semantics** — a `handoff=True` spec makes that delegation the
   run's final answer.

## Section 12: bounded parallel workers

`run_parallel(spec_tasks, max_workers)` fans independent delegations out via
`ThreadPoolExecutor`, preserving input order in results and aggregating
failures per child (one child failing must not cancel siblings; timeouts are
per-child). Deterministic tests use barriers, not sleeps.
