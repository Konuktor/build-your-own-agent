# Chapter 00 — Your First LLM Call

**Goal:** understand exactly what happens when your code talks to a language
model — messages in, message out — and finish with a working terminal chat.

---

## 1. What we are building

```text
┌────────────┐   messages    ┌─────────────────┐  HTTP POST   ┌──────────┐
│ Your code  │ ────────────▶ │ LLM client      │ ───────────▶ │ Provider │
│            │               │ (this chapter)  │              │ API      │
│            │ ◀──────────── │                 │ ◀─────────── │          │
└────────────┘   response    └─────────────────┘  JSON        └──────────┘
```

A "chat model" is a function from **a list of messages** to **one new
message**. That is the entire mental model. Everything else in this course —
tools, agents, memory — is bookkeeping around this list.

## 2. Why this concept exists

- **Messages have roles.** `system` sets standing behavior, `user` carries the
  task, `assistant` is what the model said before. The provider does not
  remember anything between calls: *you* resend the full history every time.
- **Models are stateless.** "The conversation" lives in your process. Once you
  internalize this, context management (Chapter 03) becomes obvious.
- **Tokens are the unit of billing and limits.** Roughly 4 characters ≈ 1
  token for English. Every request re-pays for the whole history.

## 3. The minimal implementation

`byoa.llm` gives us two implementations of one tiny interface:

```python
class LLM:
    def complete(messages, *, tools=None) -> LLMResponse
```

- `OpenAICompatLLM` — plain `urllib` HTTP against any OpenAI-compatible
  endpoint (`BYOA_BASE_URL`, `BYOA_API_KEY`, `BYOA_MODEL`). No SDK.
- `FakeLLM` — replays a script you provide. Deterministic, offline, free.
  It powers the whole test suite.

Look at `src/byoa/llm/openai_compat.py`: it serializes messages to JSON,
POSTs them to `/chat/completions`, parses `choices[0].message`. That is all a
provider SDK does at its core.

## 4. Run the steps

```bash
# Offline (no key needed):
python chapters/00-first-llm/step_01_messages_and_config.py
python chapters/00-first-llm/step_02_first_completion.py
python chapters/00-first-llm/step_03_mini_chat.py

# With a real OpenAI-compatible provider:
export BYOA_API_KEY=... BYOA_BASE_URL=https://api.openai.com/v1 BYOA_MODEL=gpt-4o-mini
python chapters/00-first-llm/step_02_first_completion.py --live
byoa-chat                      # real chat REPL
byoa-chat --demo               # scripted demo chat, no key needed
```

## 5. Expected behavior

- `step_01` prints the exact JSON body that would be sent to the provider.
- `step_02` prints one completion (offline: the scripted reply).
- `step_03` runs a multi-turn chat where *every* turn resends the growing
  history — watch the request grow.

## 6. Failure modes worth knowing

| Symptom | Cause | Fix |
|---|---|---|
| `HTTP 401` | wrong/missing `BYOA_API_KEY` | export the key |
| `HTTP 404` | base URL missing `/v1`, or unknown model | check both vars |
| `Cannot reach provider` | wrong host / server down | verify URL with curl |
| Model "forgets" earlier turns | history not resent | append, don't replace |

## 7. Exercises

1. Change the system prompt so the assistant answers only in haiku; observe
   how strongly (and how unreliably) prompts shape behavior.
2. Print token counts per turn using `byoa.context.estimate_tokens`. How fast
   does a long chat grow?
3. Add streaming output to `step_03` using `LLM.stream()`.

## Next

Chapter 01 — let the model call *your* Python functions: tool calling.
