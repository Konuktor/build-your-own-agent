# Chapter 03 — Context Engineering

**Goal:** treat the context window as a budget you manage explicitly — with
measurable truncation, eviction, and summarization.

---

## 1. What we are building

```text
full history                    fitted view sent to the model
┌───────────────┐               ┌───────────────────────────┐
│ system        │  always kept  │ system                    │
│ user (task)   │──────────────▶│ [context summary] ...     │ ← old span summarized
│ tool (8k out) │  truncated    │ user (task)               │
│ ... 40 more   │  evicted      │ tool (4k, head+tail kept) │
│ recent 6 msgs │  kept         │ last messages             │
└───────────────┘               └───────────────────────────┘
                                stats: tokens, dropped, summarized
```

## 2. Why this concept exists

Agents with perfect tools still fail when their context degrades:

- **Blowup** — long tool outputs and many turns exceed the window; requests
  start failing or get silently truncated by the provider.
- **Distraction** — stale observations bury the task; the model "forgets"
  instructions that are still in the window but far away.
- **Cost** — every turn re-sends everything; unmanaged growth is quadratic
  in dollars.

Chapter 00 established that the model is stateless: *the message list is the
agent's mind*. Context engineering is editing that mind deliberately.

## 3. The implementation (`src/byoa/context/`)

- `estimate_tokens` — chars/4 heuristic; the *budgeting logic* is the lesson,
  not the tokenizer.
- `truncate_middle(text, limit)` — keep head + tail of oversized outputs;
  errors live at both ends.
- `ContextManager.fit(messages)` — deterministic three-step policy:
  1. truncate individual oversized `tool` results,
  2. replace the oldest span with one summary message (if summarizer given),
  3. else drop oldest non-system messages, always keeping the most recent.
- Returns `ContextStats` so every fit is measurable in tests.

The loop integrates it as a *view*: canonical history stays intact for you;
only what gets sent is compacted.

## 4. Run

```bash
python chapters/03-context-engineering/step_01_token_math.py
python chapters/03-context-engineering/step_02_truncation.py
python chapters/03-context-engineering/step_03_fit_budget.py
python chapters/03-context-engineering/step_04_summarize.py
python chapters/03-context-engineering/final.py
```

## 5. Expected behavior

`final.py` builds a conversation far over budget and prints before/after
tables plus `ContextStats`. Deterministic: run twice, same output.

## 6. Failure modes

| Failure | Symptom | Mitigation |
|---|---|---|
| no management | API errors past context limit / silent provider truncation | fit() each turn |
| head-only truncation | error at end of output lost | middle truncation keeps tail |
| summarizing everything | details lost early | summarize only evicted spans |
| dropping the task | agent wanders | keep recent N + never touch system |

## 7. Exercises

1. Set `keep_recent=2` vs `10`; compare how much survives.
2. Write a test asserting the final user task is never dropped. Does our
   default policy already guarantee it? When would it not?
3. Replace `estimate_tokens` with a real tokenizer count via tiktoken and
   measure the drift on this chapter's fixtures.

## Next

Chapter 04 — assemble everything into a coding agent.
