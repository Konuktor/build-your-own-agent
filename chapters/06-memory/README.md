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
