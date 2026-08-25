# Chapter 02 — The Agent Loop

**Goal:** build the engine that turns "a model with tools" into an agent that
runs autonomously — and learn every way it can go wrong.

---

## 1. What we are building

```text
        ┌────────────────────────────────────────────┐
        │                AgentLoop                   │
        │                                            │
task ──▶│  messages = [system] + history + [user]    │
        │  ┌──────────────────────────────────────┐  │
        │  │ while turn < max_turns:              │  │
        │  │   resp = LLM(messages, tools)        │  │
        │  │   if no tool_calls: return answer    │  │
        │  │   for call in tool_calls:            │  │
        │  │     result = registry.execute(call)  │  │
        │  │     messages.append(tool result)     │  │
        │  └──────────────────────────────────────┘  │
        └────────────────────────────────────────────┘
```

## 2. Why this concept exists

Chapter 01 ran *one* round trip by hand. Autonomy is just `while`: keep
feeding observations back until the model stops calling tools. But a naive
`while True` is dangerous, so the loop carries four safety properties:

1. **Max turns** — bounded cost; `stop_reason="max_turns"` tells you it hit.
2. **Termination semantics** — an assistant message with *no* tool calls ends
   the run. That's the contract.
3. **Error containment** — tool failures are observations (`ERROR:`/`DENIED:`),
   never exceptions that kill the loop.
4. **Trace** — every request/call/result recorded so you can audit what
   actually happened (see `result.trace.render()`).

## 3. Implementation

- Hand-rolled loop: `step_01_loop_by_hand.py` (~40 lines).
- Production version used everywhere else: `src/byoa/agent/loop.py`
  (`AgentLoop` + `AgentResult` + `Trace`).

## 4. Run

```bash
python chapters/02-agent-loop/step_01_loop_by_hand.py
python chapters/02-agent-loop/step_02_use_agentloop.py
python chapters/02-agent-loop/final.py --failure-mode max_turns
python chapters/02-agent-loop/final.py --failure-mode malformed_args
python chapters/02-agent-loop/final.py                       # success case
```

## 5. Expected behavior

The success demo completes a two-tool task and prints its trace.
Failure modes show bounded termination and self-correction instead of crashes.

## 6. Failure modes

| Mode | What happens | Guard |
|---|---|---|
| model loops forever calling tools | run hits `max_turns`, returns partial output | budget |
| malformed arguments | validation error goes back to model; it retries | observation |
| hallucinated tool name | `ERROR: unknown tool` lists valid names | registry |
| tool raises unexpectedly | caught at boundary, returned as `ERROR:` | try/except |

## 7. Exercises

1. Set `max_turns=2` on a 3-turn task; inspect `AgentResult.stop_reason`.
2. Add an event printer via `on_event=` and watch events stream live.
3. Give the loop a tool that sleeps 5s; think about where timeouts belong
   (hint: Chapter 04's shell policy).

## Next

Chapter 03 — what happens to `messages` when the task outgrows the window.
