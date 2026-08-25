# Chapter 00 — LLM Fundamentals

**Goal:** master the complete surface of talking to a language model —
messages, completions, streaming, typed errors, retries, timeouts, and
capability negotiation — provider-independently.

---

## 1. What we are building

```text
┌────────────┐  messages   ┌──────────────────────┐ HTTP/JSON ┌──────────┐
│ Your code  │────────────▶│ byoa.llm             │──────────▶│ Provider │
│            │             │ · complete()         │           │ API      │
│            │◀────────────│ · stream_events()    │◀──────────│          │
└────────────┘  response  │ · typed errors       │  SSE      └──────────┘
                          │ · bounded retries    │
                          │ · capabilities       │
                          └──────────────────────┘
```

A "chat model" maps **a list of messages** to **one assistant message**. The
model is stateless: *you* own the history and resend it every call.

## 2. Messages

Roles (neutral internally, mapped per provider):

| Role | Meaning |
|---|---|
| `system` | standing instructions; some providers call this `developer` — conceptually the same slot, first message, highest instruction priority |
| `user` | task / question |
| `assistant` | prior model output; may carry `tool_calls` |
| `tool` | result of exactly one tool call (`tool_call_id` links it) |

```python
Message(role="user", content="Explain tokens")
```

## 3. Completion results

`LLMResponse` carries everything an agent needs without leaking vendor JSON:

- `message` — text and/or `tool_calls`
- `finish_reason` — `"stop" | "length" | "tool_calls" | "content_filter" | ...`
- `usage` — input/output tokens (`Usage` objects add together)
- `raw` — optional provider metadata (ids), never required downstream

## 4. Streaming

`stream_events()` yields typed events:

```text
text_delta       piece of assistant text
tool_call_delta  fragment of tool-call arguments (concatenate per index!)
finish           exactly one terminal event per stream
```

**Why fragments matter:** providers stream tool arguments as JSON *pieces*
(`'{"a"'`, then `': 1}'`). Naive code that parses each event separately
crashes. Hosts must accumulate per `tool_call_index`.

Guarantees implemented in both FakeLLM and OpenAICompatLLM:
- malformed SSE line or bad JSON chunk → `MalformedResponseError`
- connection lost mid-stream → `TransportError`
- abrupt EOF → still exactly one synthetic `finish` event

## 5. Error taxonomy

Every failure is a typed exception (`byoa.llm.errors`) so callers branch on
*type*, never on message strings:

| Error | Trigger | Retryable? |
|---|---|---|
| `AuthenticationError` | 401/403 | no |
| `RateLimitError` | 429 (+ parsed `Retry-After`) | yes |
| `TimeoutLLMError` | deadline exceeded | yes |
| `TransportError` | DNS/refused/reset | yes |
| `ContextWindowExceededError` | 400 + context-length signal | no — shrink input |
| `MalformedResponseError` | protocol violation | no |
| `APIStatusError` | other mapped statuses | no |

Naive failure demo:

```python
try: ...
except Exception:
    time.sleep(5); retry   # retries a bad key forever; never fixes context overflow
```

## 6. Bounded retries

`RetryPolicy` + `run_with_retries`:

- only transient types retry (`is_retryable`)
- exponential backoff capped at `max_delay_s`; hard attempt cap
- the sleep function is **injected**, so tests are instant and deterministic
- exhaustion raises `RetryExhaustedError` chained from the last cause

Streaming is deliberately never auto-retried: partial output may already be
consumed. Retrying silently could double-print text.

## 7. Timeouts & capabilities

- Every network call carries `timeout_s` (connect+read). Deadlines become
  `TimeoutLLMError`.
- `Capabilities` declares what a model supports (`streaming`,
  `tool_calls`, ...). Check it instead of assuming all APIs are identical.

## 8. FakeLLM — the deterministic model

Script items: text, `Message`, `(name, args)` tuples, lists of tuples,
dicts, `ScriptedStream(chunks=(...))` for exact stream chunking, and raw
`Exception` instances injected into turns. Requests are recorded
(`llm.requests`), usage accumulates (`llm.total_usage`), and an exhausted
script raises loudly — silent infinite loops cannot hide in CI.

## 9. Run the steps

```bash
python chapters/00-first-llm/step_01_messages_and_config.py
python chapters/00-first-llm/step_02_first_completion.py
python chapters/00-first-llm/step_03_mini_chat.py
python chapters/00-first-llm/step_04_errors_and_retries.py     # failure demos
python chapters/00-first-llm/step_05_streaming.py              # event streams
python chapters/00-first-llm/final_chat.py --demo              # REPL on FakeLLM

# live variants where supported:
python chapters/00-first-llm/step_02_first_completion.py --live
byoa-chat
```

## 10. Failure modes summary

| Failure | Symptom | Contained by |
|---|---|---|
| wrong key | immediate 401 | `AuthenticationError` (no retry) |
| rate limit burst | intermittent 429 | `RetryPolicy` backoff |
| long chat grows cost | slow/expensive calls | token math (ch03 budgets) |
| fragmented tool args crash parser | JSONDecodeError mid-stream | argument buffers per index |
| provider outage | hangs forever | timeouts → `TimeoutLLMError` |

## 11. Evaluation

The gate test (`tests/test_llm_gate.py`) runs a complete scenario against a
simulated flaky provider: request #1 gets 429, retry succeeds, the model
calls a calculator through the real registry, the observation returns, and
the final answer arrives with correct usage totals (42 in / 10 out).

## 12. Exercises

1. Add a `content_filter` finish-reason handler to step_02.
2. Write a test proving `RetryPolicy` never sleeps after the final attempt.
3. Extend FakeLLM with a scripted `ContextWindowExceededError` and shrink the
   prompt via ContextManager before retrying.

## Next

Chapter 01 — let the model call your functions: tool calling.
