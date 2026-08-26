# Context Architecture

Source: `src/byoa/context/{budget,strategies,summarize,eval,fixtures}.py`
Script: `scripts/run_context_eval.py` (regenerates every number below)

## Invariant

Canonical conversation state is owned by the loop; strategies return fresh
*views*. A test applies every strategy and asserts zero mutation.

## Strategy progression & measured table

Fixture: 77-message conversation with two sentinels (early instruction
"French", early fact "ORBIT-7"); reference budget 1200 tokens.

| strategy | tokens | kept | facts | fits |
|---|---|---|---|---|
| full-history | 2985 | 77 | both | OVER |
| last-n(6) | 260 | 7 | none LOST:French,ORBIT-7 | yes |
| middle-out | 286 | 9 | French LOST:ORBIT-7 | yes |
| token-budget | 888 | 24 | none LOST:both | yes |
| +summary | 294 | 8 | none LOST:both (paraphrase) | yes |
| importance-pins | 912 | 25 | ORBIT-7 LOST:French | yes |
| relevance-select | 68 | 4 | both | yes |

Lessons encoded in assertions: pins protect only marked messages; summaries
destroy exact strings; lexical selection wins when query shares vocabulary
(see RAG for its failure mode).

## Integration point

`AgentLoop(context_manager=...)` compacts only the *view* sent each request;
usage accounting and traces always reflect what was actually sent.
