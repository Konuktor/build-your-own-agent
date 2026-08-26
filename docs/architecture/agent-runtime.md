# Agent Runtime

Source: `src/byoa/agent/{loop,limits,planning,subagents}.py`

## Turn lifecycle with all guards

```text
run(task)
  └─ for turn in 1..max_turns:
       ├─ budget_tracker.violation()?      → stop "budget_exceeded"
       ├─ should_cancel()                  → stop "cancelled"
       ├─ wall clock exceeded?             → stop "time_budget"
       ├─ tool-call cap reached?           → stop "max_tool_calls"
       ├─ consecutive-error budget?        → stop "error_budget"
       ├─ view = ContextManager.fit(msgs)  # canonical history untouched
       ├─ span(model) → LLM(view, tools)   # usage recorded on span+budget
       ├─ no tool calls?                   → SUCCESS ("completed")
       └─ execute batch (parallel, ordered)
            ├─ per-call span (status error on ToolResult failure OR shell≠0)
            ├─ repetition window check     → stop "repetition_detected"
            └─ error streak check
```

Every stop reason is a distinct value on `AgentResult.stop_reason` and is also
written to the trace's root span attributes.

## Verification pipeline

`VerifiedAgent` = plan (`make_plan`, optional dedicated `planner_llm`) →
execute via CodingAgent loop → objective gates:

- `CommandVerifier` (exit 0), `FileVerifier` (contains/excludes),
  `DiffVerifier` (workspace changed), `StructuredOutputVerifier`
  (mechanically parsed JSON types), `CallbackVerifier`,
  and optionally `SelfCheckVerifier` — which can NEVER be the only gate.

Failed rounds are recorded as `AttemptRecord`s and fed back as repair context,
bounded by `max_repair_rounds`.

## Delegation

See [subagents.md](subagents.md): scoped toolsets, explicit context passing,
provenance records, handoff semantics, bounded parallel fan-out.
