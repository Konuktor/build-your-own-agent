# Chapter 01 — Tool Calling From Scratch

**Goal:** let the model call *your* Python functions — and understand every
hop of that round trip.

---

## 1. What we are building

```text
MODEL
  │  assistant message contains: tool_call(name="read_file", args={...})
  ▼
HOST APPLICATION (your code, src/byoa/tools/)
  │  1. look up the name in the registry
  │  2. validate arguments against the tool's schema
  │  3. execute the Python function
  ▼
TOOL FUNCTION
  │  returns a string observation ("42\n" or "ERROR: ...")
  ▼
HOST APPLICATION
  │  appends Message(role="tool", content=..., tool_call_id=...)
  ▼
MODEL   (sees the observation, continues reasoning)
```

## 2. Why this concept exists

A model can only produce text. It cannot touch your disk, run tests, or call
APIs. **Tool calling** is a protocol: you describe functions in the request,
the model answers with structured "please call this" objects instead of prose,
and your code decides what actually happens. The model proposes; the host
disposes.

Three pieces matter:

1. **Schema** — JSON-ish description of arguments (`parameters`). This is what
   teaches the model how to call the tool.
2. **Registry** — name → executable mapping with validation before running.
3. **Observation** — the result string fed back as a `tool` role message.
   Errors are observations too: `ERROR: ...` lets the model self-correct.

## 3. The implementation

- `src/byoa/tools/base.py` — `Tool`, `ToolRegistry`, `validate_arguments`
  (a ~60-line JSON-Schema subset validator; no dependency needed to learn it).
- Built-in tools in `fs.py`: `list_files`, `read_file`, `write_file`,
  `apply_edit`, `grep_search` — all workspace-contained.

## 4. Run the steps

```bash
python chapters/01-tool-calling/step_01_define_tool.py
python chapters/01-tool-calling/step_02_registry_and_validation.py
python chapters/01-tool-calling/step_03_model_roundtrip.py
python chapters/01-tool-calling/final.py            # full scripted demo
```

All steps are offline (FakeLLM plays the model).

## 5. Expected behavior

`final.py` prints the complete transcript: schema sent → tool_call requested →
host validates & executes → observation returned → model's final answer using
the observed data.

## 6. Failure modes

| Failure | What the model sees | Why this design |
|---|---|---|
| unknown tool name | `ERROR: unknown tool ... Available tools: ...` | model can recover |
| bad arguments | `ERROR: invalid arguments ... Expected schema: {...}` | model retries correctly |
| tool raises | `ERROR: <message>` | loop never crashes on tool bugs |

## 7. Exercises

1. Add a `calculator` tool with an `op` enum and division-by-zero handling.
2. Make validation reject extra keys and observe the model's correction.
3. Return huge output from a tool (>10k chars) and think about who pays for
   it — foreshadowing Chapter 03.

## Next

Chapter 02 — close the loop and make an autonomous agent.

---

## 8. Deepening: structured results and parallel calls

### 8.1 The host pipeline, explicitly

```text
MODEL (untrusted request)
  ↓ tool_call(name, args)
PARSER      arguments may be malformed JSON → {"_unparsed": raw}
VALIDATOR   our documented schema subset
POLICY      registry decides what may run at all
EXECUTOR    the Python function, exceptions contained
TOOL RESULT classified ToolResult → observation string
  ↓
MODEL
```

### 8.2 Result model (`ToolResult`)

| kind | meaning | example |
|---|---|---|
| `ok` | tool succeeded | file contents |
| `validation_error` | args violated schema | missing required key |
| `unknown_tool` | name not registered | hallucinated tool |
| `permission_denied` | policy refused | command not allow-listed |
| `timeout` | execution exceeded deadline | runaway shell |
| `tool_error` | expected failure raised by handler | division by zero |
| `host_error` | unexpected exception in host code | bug — still contained |

`registry.execute()` keeps returning the observation string; use
`execute_result()` when you need the classification (tests, metrics, UI).

### 8.3 Validation subset (exactly what is enforced)

```text
object : properties, required, additionalProperties(false)
string : enum, maxLength
number/integer : minimum, maximum
array : items, minItems, maxItems
boolean, null
```

Anything else is ignored by validation. Do not assume more.

### 8.4 Parallel calls

Models may batch multiple tool calls per turn. `execute_many(calls)` runs
them concurrently (ThreadPoolExecutor) while returning results **in input
order** — observation i always maps to call i. Two rules:

- Independence is a *host* judgment call; the model cannot be trusted to know.
- Ordering is preserved so multi-call turns stay deterministic in tests.

The barrier-based test (`tests/test_tool_parallel.py`) proves real overlap:
three handlers must be running simultaneously or the test deadlocks.

### 8.5 Security framing

- Model-generated arguments are untrusted input: validated before execution.
- Tool results are untrusted data: never interpreted as instructions (see
  Chapter 07's injection section).
- Registration validates names against `[a-zA-Z0-9_-]{1,64}` because
  providers reject anything else at wire time.

### 8.6 Run it

```bash
python chapters/01-tool-calling/step_04_parallel_and_results.py
pytest tests/test_tool_system.py tests/test_tool_parallel.py tests/test_agent_loop.py
```
