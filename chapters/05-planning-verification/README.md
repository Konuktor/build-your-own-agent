# Chapter 05 — Planning and Verification

**Goal:** replace `generate → done` with an explicit pipeline where plans are
data and verification is code.

---

## 1. What we are building

```text
task ──▶ Planner (LLM → JSON steps) ──▶ Task list (visible!)
                                           │
                                           ▼
                                    AgentLoop executes
                                           │
              ┌────────────────────────────┴──────────────┐
              ▼                                           ▼
      Verification gates                             repair round?
      ├─ CommandVerifier  (tests exit 0)      if FAIL: feed failures
      ├─ DiffVerifier     (workspace changed) back into the loop,
      └─ SelfCheckVerifier(LLM PASS/FAIL,     bounded retries
        parsed mechanically)
              │
              ▼
        SUCCESS / FAILED report
```

## 2. Why this concept exists

A model that *says* "done" has finished nothing. Real agents earn completion:

- **Plans as data** — `make_plan()` returns a `Plan` object a human can read
  and edit before execution; the same list drives the todo tools.
- **Verification must be observable** — a gate is a function returning
  `VerificationResult(passed: bool, detail: str)`. The self-check's verdict is
  parsed from a literal `VERDICT: PASS` line, so tests can hold it accountable.
- **Repair rounds** — failed verification details are fed back like a human
  reviewer's comments; retries are bounded (`max_repair_rounds`).

## 3. Implementation

All in `src/byoa/agent/planning.py`: `make_plan`, `parse_plan`,
`CommandVerifier`, `DiffVerifier`, `SelfCheckVerifier`, `VerifiedAgent`.

## 4. Run

```bash
python chapters/05-planning-verification/step_01_plan_from_llm.py
python chapters/05-planning-verification/step_02_verifiers.py --workspace /tmp/somewhere
python chapters/05-planning-verification/final.py            # full verified run (offline)
```

## 5. Expected behavior

The final demo shows attempt #1 failing the command verifier (the scripted
model makes the wrong edit), then attempt #2 fixing it. The report lists every
gate with PASS/FAIL and ends `SUCCESS` after 2 attempts.

## 6. Failure modes

| Failure | Guard |
|---|---|
| planner emits prose, not JSON | `extract_json_array` + `PlanParseError` fallback to single-step plan |
| model claims done without changes | `DiffVerifier` fails |
| tests fail after edit | `CommandVerifier` fails → repair round |
| endless repair loops | bounded rounds; final report says FAILED |

## 7. Exercises

1. Add a verifier that checks `git diff --stat` is under N lines.
2. Make the plan interactive: print it and require a `--yes` flag to proceed.
3. Break the VERDICT parsing (accept 'PASS' anywhere) and write the test that
   catches why that's weaker.

## Next

Chapter 06 — memory beyond a single conversation.

---

## 8. Deepening: plans as data, objective gates, tracked repairs

### 8.1 Typed tasks with dependencies

Plans now parse into `PlanTask(id, description, depends_on)` nodes. Rich
planner output (ids + deps) forms a DAG validated eagerly:

```text
["read files", {"id":"edit","description":"edit","depends_on":["t1"]}, ...]
```

`plan.execution_order()` topologically sorts; unknown deps and cycles raise
`PlanParseError` at parse time — a malformed plan never reaches execution.

### 8.2 The verifier family

| Verifier | Objective? | Checks |
|---|---|---|
| `CommandVerifier` | ✅ | command exits 0 |
| `FileVerifier` | ✅ | file exists / contains / excludes strings |
| `DiffVerifier` | ✅ | workspace actually changed |
| `StructuredOutputVerifier` | ✅* | model returns JSON with required keys+types (*mechanically parsed) |
| `CallbackVerifier` | ✅ | any callable → bool/VerificationResult |
| `SelfCheckVerifier` | ⚠️ | LLM verdict line, parsed mechanically |

**The rule this chapter teaches:** *a claim is not verification.* Constructing
a VerifiedAgent whose only gate is an LLM self-check raises:

```python
ValueError: VerifiedAgent requires at least one OBJECTIVE verifier ...
```

### 8.3 Tracked repair cycle

Every round records an `AttemptRecord(attempt, failed_gates, output_tail)`;
the report carries them all, so post-mortems show exactly which gate failed
on which attempt and what the model said before failing.

### 8.4 Tests & demos

```bash
pytest tests/test_planning.py tests/test_planning_deep.py
```

Covers: DAG order/cycles, every verifier happy+failure path, self-check-only
rejection, and a two-attempt repair where the first attempt's failed gates are
recorded before the fix lands.
