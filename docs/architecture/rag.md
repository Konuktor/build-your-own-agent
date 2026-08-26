# RAG Architecture

Source: `src/byoa/retrieval/` · Ablation: `scripts/run_rag_eval.py`
Chapter: `chapters/07-rag/`

## Pipeline stages (all swappable)

```text
ingest → chunk(paragraph|headings|recursive) → index(BM25 ∪ dense)
query → transforms(normalize|multi-query|HyDE) → retrieve → RRF fusion
→ rerank(noop|lexical|LLM) → dedupe → pack(<untrusted_evidence>, E1..En)
→ GroundedAnswerer → citation firewall → abstention
```

## Measured ablation (fixture corpus, 6 graded queries)

| Method | Recall@5 | MRR | nDCG@5 | HitRate |
|---|---|---|---|---|
| BM25(800) | 0.583 | 0.667 | 0.638 | 0.667 |
| Dense(800) | 0.917 | 0.833 | 0.848 | 1.000 |
| Hybrid | 0.917 | 0.917 | 0.910 | 1.000 |
| Hybrid+rerank | 0.917 | 0.917 | 0.910 | 1.000 |

Regenerate after any change; the runner asserts determinism across two runs.

## Fabrication resistance

1. Evidence quotes must appear verbatim in sources (`quote_in_source`).
2. Answers may cite only pipeline-issued `E#` ids; unknown ids stripped and
   reported.
3. Uncited factual sentences dropped when `enforce_citations=True`.
4. No usable evidence ⇒ explicit "Insufficient evidence to answer."
5. Retrieved text renders inside `<untrusted_evidence>` with an explicit
   not-commands header — the same boundary the security suite attacks.

## Embedding honesty

`HashingEmbedder` = deterministic character-n-gram hashing: word-form level
similarity only. The fixtures keep a vocabulary-mismatch failure case visible
("user authentication" vs a page that says "sign-in"); real semantic closure
requires trained embedding models behind the same protocol.
