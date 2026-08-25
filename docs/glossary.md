# Glossary

Definitions as used in this repository — mechanism-first, not marketing.

**Agent loop**
The `while` that sends messages+tool schemas to a model, executes requested
tool calls, appends observations, and repeats until the model replies without
tool calls or a turn budget is exhausted.

**Allow-list (shell)**
The explicit set of command patterns (`fnmatch`) a policy will execute;
everything else is denied *as an observation*.

**BM25**
A bag-of-words ranking function combining term-frequency saturation (`k1`),
document-length normalization (`b`), and inverse document frequency. See
`byoa/retrieval/bm25.py` for the formula.

**Chunking**
Splitting documents into retrieval-sized passages: paragraph merging first,
hard splits with character overlap when paragraphs exceed the target size.

**Claim / Evidence / Source**
Research dataclasses with enforced relationships: evidence quotes occur
verbatim in sources; claims cite evidence ids; reports render only validated
claims.

**Context engineering**
Deliberately managing the message list an agent sends each turn: truncation
of oversized outputs, eviction of old spans, optional summarization, always
preserving system prompts and recent turns.

**Error-as-observation**
Design rule: failures inside tools return `ERROR: ...` strings to the model
so it can self-correct; exceptions never escape to crash the loop.

**FakeLLM**
Scripted deterministic model used by all tests/demos. Raises when the script
is exhausted so unintended loops fail loudly in CI.

**Hashing embedder**
Deterministic embedding via hashed character n-grams (the "hashing trick").
Captures lexical/word-form similarity; explicitly does not capture meaning.

**MCP (Model Context Protocol)**
An open protocol for exposing tools/resources to models. Planned (see
ROADMAP); not part of v0.1.

**Observation**
The string returned by a tool into a `role="tool"` message; the model's only
window onto side effects.

**PageState / refs**
Browser-agent observation format: title + readable text + interactive
elements labeled `[e1]`, `[e2]`, ... Actions address elements by ref.

**Repair round**
A bounded re-execution of an agent after verification failure, seeded with
the failed gates' details.

**Token estimate**
chars/4 heuristic for budgeting. Deterministic on purpose; swap in real
tokenizers in production without changing the logic around it.

**Tool schema**
JSON-Schema-subset description of a tool's arguments sent to providers;
validated locally before execution by our own validator.

**Trace**
Ordered event log (`llm_request`, `tool_call`, `tool_result`, `final`)
captured during a run and rendered for audits.
