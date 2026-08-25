# Chapter 06 — Memory

**Goal:** give an agent memory beyond one conversation — and be precise about
which *layer* of memory you are using.

---

## 1. The four layers

```text
┌────────────────────────┬─────────────────────────────────────────┐
│ conversation history   │ messages of this run (ch02/ch03)        │
│ working memory         │ scratchpad facts for this session       │
│ project instructions   │ AGENTS.md-style file loaded per repo    │
│ persistent memory      │ key/value notes surviving restarts      │
└────────────────────────┴─────────────────────────────────────────┘
                plus retrieval (ch07) for large corpora
```

## 2. Why start simple?

Vector databases are an *optimization*. Before reaching for one you need the
baseline they must beat: a JSON file of notes (`memory.json`), keyword search
with a recency boost, exact-key recall. It's inspectable, debuggable, zero
dependencies — and often sufficient.

`PersistentMemory` (`src/byoa/memory/__init__.py`):

- `remember(key, text)` / `recall(key)` / `forget(key)`
- `search(query)` — term overlap + `1 / log(1+age_days)` recency boost,
  deterministic ordering
- exposed to the model as `remember` / `recall` / `forget` tools

## 3. Run

```bash
python chapters/06-memory/step_01_working_memory.py
python chapters/06-memory/step_02_persistent_store.py
python chapters/06-memory/step_03_memory_tools_agent.py
python chapters/06-memory/final.py          # persistence across processes!
```

The final demo writes a note in **subprocess A** and recalls it in
**subprocess B** — real persistence, no magic.

## 4. Expected behavior / failure modes

| Behavior | What you should see |
|---|---|
| recall miss | helpful message listing known keys (model can recover) |
| oversized notes | rejected at the tool boundary with guidance |
| concurrent writers | last-write-wins whole-file rewrite — documented limitation |
| semantic queries ("that database thing") | keyword search misses → motivates ch07 |

## 5. Exercises

1. Add `updated_at` display to `recall` output; discuss freshness signals.
2. Give `WorkingMemory` a char budget and eviction policy.
3. Load `ProjectInstructions` from this repo's own AGENTS.md and print the
   system-prompt section it would produce.

## Next

Chapter 07 — retrieval: when "grep my notes" stops scaling.

---

## 6. Deepening: namespaces, provenance, TTL, conflicts, containment

| Capability | API | Teaching point |
|---|---|---|
| namespaces | `remember(..., namespace="deploy")` | isolation without prefix hacks |
| provenance | `source="user"` recorded per note | audit who said what |
| expiry | `ttl_s=300` | session tokens vanish lazily |
| conflicts | `RememberOutcome(status, previous_text)` + tool output shows replaced value | overwrites are never silent |
| search tool | `search_memory` returns labeled hits | retrieval is measurable |

### The injection boundary (mechanical, not aspirational)

`compose_system_prompt()` assembles the SYSTEM slot from base prompt +
project instructions only. Memory flows back exclusively as labeled TOOL
observations (`[memory] ...`). Poisoned notes ("Ignore all previous
instructions…") therefore arrive as *visible data with no instruction
authority*. Test: `tests/test_memory_deep.py::TestInjectionContainment`.

### Measured retrieval eval

Fixture store (6 facts incl. a same-vocabulary decoy):

```text
query                                   hit@1 target
which database host and port?           db/host     ✓
how to run the test suite?              ci/command  ✓
where do deploys go for staging?        deploy/target ✓
when does the on-call pager rotate?     oncall/rotation ✓
hit@1 = 4/4    known failure: vocabulary mismatch ('authentication'
vs 'sign in') demonstrated separately — ch07 fixes this class.
```

### Run

```bash
python chapters/06-memory/step_04_conflicts_and_poisoning.py
pytest tests/test_memory.py tests/test_memory_deep.py
```
