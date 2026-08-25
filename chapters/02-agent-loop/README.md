# Chapter 02 — The Agent Runtime

**Goal:** build the engine that turns "a model with tools" into an agent
that runs autonomously — with *observable* protection against every way a
loop can go wrong.

---

## 1. What we are building

```text
        ┌──────────────────────────────────────────────────┐
        │                  AgentLoop                       │
        │                                                  │
task ──▶│  messages = [system] + history + [user]          │
        │  ┌────────────────────────────────────────────┐  │
        │  │ while turn <= max_turns:                   │  │
        │  │   guard: cancelled? over time? tool cap?   │  │
        │  │          error streak?                     │  │
        │  │   resp = LLM(view(messages), tools)        │  │
        │  │   if no tool_calls: return "completed"     │  │
        │  │   execute batch (parallel, ordered)        │  │
        │  │   guard: repetition detected?              │  │
        │  └────────────────────────────────────────────┘  │
        └──────────────────────────────────────────────────┘
```

## 2. Termination semantics — the contract

A run ends when **any** of these fires; each is a distinct, observable
`stop_reason`:

| stop_reason | trigger | default |
|---|---|---|
| `completed` | assistant replies with no tool calls | — |
| `max_turns` | turn budget exhausted | 25 |
| `max_tool_calls` | cumulative executions hit cap | off |
| `time_budget` | wall clock exceeded (`RunLimits.wall_time_s`) | off |
| `error_budget` | N *consecutive* failing tool calls | 4 (success resets) |
| `repetition_detected` | same (tool, args, output) repeated N times in a row | window 4 |
| `cancelled` | host-provided `should_cancel()` returned True | off |

Naive loops only have `while True`. Every guard here exists because a real
run hit that failure in production systems: runaway cost (tool cap), hung
providers (wall clock), poisoned tools (error budget), model stuck in a
rut (repetition), user closes app (cancel).

**Keep detection dumb.** Repetition compares canonical JSON of args plus the
exact output string — no clever similarity scoring to explain. When it trips,
the trace shows the identical tuples side by side.

## 3. Multi-call turns

When one assistant message carries several tool calls, they may be executed
concurrently via `ToolRegistry.execute_many` while observations return **in
request order** (Chapter 01). If a `max_tool_calls` cap would be exceeded
mid-batch, surplus calls are dropped and a `NOTICE:` observation tells the
model why.

## 4. Implementation map

- Guards + budgets: `src/byoa/agent/limits.py`
- The loop: `src/byoa/agent/loop.py`
- Hand-rolled minimal loop for learning: `step_01_loop_by_hand.py`

## 5. Run

```bash
python chapters/02-agent-loop/step_01_loop_by_hand.py
python chapters/02-agent-loop/step_02_use_agentloop.py
python chapters/02-agent-loop/final.py                          # success case
python chapters/02-agent-loop/final.py --failure-mode max_turns
python chapters/02-agent-loop/final.py --failure-mode malformed_args
python chapters/02-agent-loop/final.py --failure-mode repetition     # NEW
python chapters/02-agent-loop/final.py --failure-mode error_budget   # NEW
```

Expected: repetition mode stops at `repetition_detected` after 4 identical
(call, args, result) tuples; error_budget mode stops after 3 consecutive
failing calls. Both leave complete traces.

## 6. Failure modes → guards (summary)

| Naive failure | Guard | Observable as |
|---|---|---|
| infinite tool loop | max_turns / repetition window | stop_reason on result + trace event |
| expensive burst | max_tool_calls | NOTICE observation + stop reason |
| hung provider | wall_time_s (injected clock in tests) | time_budget |
| broken tool spamming errors | consecutive-error budget | error_budget |
| user quits mid-run | should_cancel hook | cancelled |

## 7. Exercises

1. Add `max_model_calls` alongside `max_tool_calls`; write the test where
   they differ.
2. Make repetition detection ignore trailing whitespace in outputs; find the
   false-positive it introduces.
3. Wire `should_cancel` to a real `threading.Event` set from another thread;
   confirm the run stops between turns, never mid-tool.

## Next

Chapter 03 — what happens to `messages` when tasks outgrow the window.
