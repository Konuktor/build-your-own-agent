# Chapter 07 — Retrieval / RAG From Scratch

**Goal:** build the full retrieval pipeline — chunk → index → rank → cite —
and *evaluate* it, including where it fails.

---

## 1. What we are building

```text
documents ──▶ chunking ──▶ index (BM25)  ──┐
                                           ├─▶ top-k chunks ──▶ answer w/ citations
                             embeddings ───┘        + scores
```

## 2. Why this concept exists

LLMs are unreliable about facts they never saw. Retrieval fixes the input:
find the few passages that matter, put *them* in the prompt, and make the
answer quote them. Every RAG system — including commercial chat-over-docs
products — reduces to the five stages above; the differences are quality
tuning.

## 3. The implementations (`src/byoa/retrieval/`)

| Stage | File | Notes |
|---|---|---|
| chunking | `chunking.py` | paragraph-first merge, hard split with overlap |
| ranking | `bm25.py` | full BM25 (~60 lines): saturation, length norm, IDF |
| embeddings | `embeddings.py` | hashing char-n-gram embedder + cosine; deterministic stand-in for real embedding models |
| evaluation | `eval.py` + `fixtures.py` | precision@k / MRR on labeled queries |

**Honest limits of the toy embedder:** it captures word-form similarity
("deploying" ≈ "deploy") but *not* meaning ("user authentication" vs a doc
that says "sign-in"). Real embedding models close that gap because they're
trained on meaning. The fixtures make this failure visible on purpose.

## 4. Run

```bash
python chapters/07-rag/step_01_chunking.py
python chapters/07-rag/step_02_bm25.py
python chapters/07-rag/step_03_embeddings.py
python chapters/07-rag/step_04_evaluation.py
python chapters/07-rag/final.py     # grounded answer with citations
```

## 5. Expected behavior in `final.py`

A question is answered **only from retrieved chunks**, each sentence tagged
with its source `[doc:chunk]`. If retrieval finds nothing relevant, the demo
says so instead of hallucinating.

## 6. Failure modes

| Failure | Example | Fix path |
|---|---|---|
| vocabulary mismatch | "authentication" vs "sign-in" | real embeddings / query expansion |
| chunk boundaries | answer straddles two chunks | overlap, larger size |
| common-word floods | query "the how to" dominates | BM25's idf already discounts; stopword filters if needed |
| stale corpus | answer cites outdated doc | versioning, reindex policy |

## 7. Exercises

1. Tune `k1`/`b`; plot MRR against the fixture set.
2. Add a reciprocal-rank-fusion hybrid of BM25 + embedding hits.
3. Swap `HashingEmbedder` for a provider embedding API behind the same
   `Embedder` protocol and re-run step_04.

## Next

Chapter 08 — the same discipline applied to multi-source research with
enforced citations.
