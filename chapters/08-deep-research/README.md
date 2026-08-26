# Chapter 08 — Build Your Own Deep Research Agent

**Flagship project #2.** A research pipeline where *every* claim traces to a
verbatim quote in a fetched source — fabrication is structurally rejected.

---

## 1. What we are building

```text
question
   ↓ plan_queries          LLM → 2-3 search queries (JSON)
   ↓ search + fetch        SearchProvider / Fetcher protocols
   ↓ passage extraction    chunking (ch07)
   ↓ deduplication         Jaccard shingle similarity
   ↓ evidence extraction   LLM copies quotes → VERIFIED verbatim in code
   ↓ claim synthesis       statements tied to evidence ids
   ↓ report rendering      markdown built FROM validated claims only
                           (citations derived from evidence -> always real)
   ↓ provenance audit      validate_provenance() re-checks everything
```

## 2. The core idea: separation of concerns

| Object | Meaning | Enforced by |
|---|---|---|
| `Source` | a fetched document (`S1`, `S2`...) | the fetcher |
| `Evidence` | an exact quote from one source | `quote_in_source()` check |
| `Claim` | a statement + the evidence ids it rests on | id validation at synthesis |
| `Report` | prose citing sources + all of the above | `validate_provenance()` |

If the model hallucinates a quote, the verbatim check drops it. Because the
final report is *rendered from validated claims* — never written freely by
the model — an unsupported sentence has nowhere to appear. If nothing
survives validation, the report says **"insufficient evidence"** — the most
important sentence a research system can produce.

## 3. Deterministic fixtures, real architecture

Tests and demos never touch the web: `FixtureSearchProvider` is BM25 over an
in-memory corpus (reusing Chapter 07!), `FixtureFetcher` serves documents from
a dict. Swap in real providers behind the same two protocols later.

## 4. Run

```bash
python chapters/08-deep-research/step_01_sources_and_quotes.py
python chapters/08-deep-research/step_02_run_pipeline.py
python chapters/08-deep-research/final.py            # full report (offline)
python chapters/08-deep-research/final.py --fabricate  # watch defenses fire
```

## 5. Expected behavior

The happy path produces a report where every sentence carries `[S#]`,
validated against fetched text. The `--fabricate` mode feeds the pipeline a
lying model: quotes that don't exist are dropped with reasons recorded in the
trace, and the run ends in an explicit "insufficient evidence" report.

## 6. Failure modes

| Failure | System behavior |
|---|---|
| fabricated quote | dropped (`quote not verbatim in source`) |
| invented citation `[S9]` | stripped before output |
| irrelevant corpus | empty evidence → insufficient-evidence report |
| duplicate passages | Jaccard dedupe keeps one copy |

## 7. Exercises

1. Add URL-level trust labels and downgrade claims from untrusted sources.
2. Implement query decomposition retries when evidence coverage is thin.
3. Add an optional LLM "polish" pass that rewrites the rendered bullets into
   prose — then design the verification layer it would need so polish cannot
   change facts. This is the classic trade-off between readability and
   verifiability.

## Next

Chapter 09 — agents that act on the live web: browser automation.

---

## 7. Deepening: source metadata, statuses, contradictions, SSRF

### 7.1 Richer provenance

- `Source` now carries `retrieved_at` and a 16-char content `hash`.
- `Evidence` records the **query that found it** — post-mortems can trace
  which search wording produced which quote.

### 7.2 Claim statuses (data, not vibes)

Synthesis parses a mechanical status per claim:
`supported | partially_supported | contradicted` (`unsupported` is never
accepted from the model — unsupported statements simply have no evidence ids
and are dropped). Invalid labels fall back to `supported`.

### 7.3 Contradictions are surfaced, not averaged

Contradicted claims move to an explicit report section:

```markdown
### Sources disagree
- Sources disagree about: All plans share one unlimited quota.
  (claim cites E2; opposing: E1)
```

### 7.4 Live fetching with SSRF guards (opt-in)

`SafeHttpFetcher` resolves DNS *before* connecting and refuses loopback,
private, link-local, reserved ranges and non-http(s) schemes — closing the
cloud-metadata/localhost attack path. Tests mock `getaddrinfo`, so CI stays
network-free. Honest boundary: production also needs redirect re-validation
and DNS-rebinding defenses.

### 7.5 Eval matrix

`tests/test_research_deep.py` covers: easy-supported answer, conflicting
sources, duplicate sources, missing answer (explicit insufficiency),
malicious source (poison quoted? no → insufficient), fabricated citation
attempt (dropped), plus provenance-validator regression.

### Run

```bash
pytest tests/test_research_deep.py tests/test_research_pipeline.py
python chapters/08-deep-research/final.py --fabricate   # unchanged demo still passes
```
