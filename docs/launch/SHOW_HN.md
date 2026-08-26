# Show HN draft

## Title

```
Show HN: Build Your Own Agent – Learn agent engineering from first principles
```

(Alternative, if mods prefer without "Show HN" framing in text: keep the
title exactly like this — the `Show HN` prefix is the convention.)

## First comment

I spent the last few months teaching agents, and kept hitting the same wall:
every tutorial stops at "and then the framework does this part". So I built
the course I wanted — an executable repo where you implement the mechanisms
yourself and every claim is backed by a deterministic test.

What's in it (all runnable offline on a scripted model, no API key):

- Tool calling: schema validation, registry, error-as-observation design
- The agent loop with real runaway protection (tool budgets, repetition
  detection, cancellation)
- Context engineering: 7 strategies compared on fixtures with planted facts,
  so you can *measure* what each one silently loses
- A coding agent that edits files, runs tests, fails, repairs, verifies —
  the golden demo runs it end-to-end offline
- RAG from scratch: BM25 written out (~60 lines), a hashing embedder that is
  honestly lexical-only, RRF fusion, rerankers, citation firewall, abstention
- Deep research where evidence quotes must appear verbatim in sources or they
  are dropped structurally
- MCP client + server against the current 2026-07-28 spec (stateless core,
  MRTR, mirrored HTTP headers), stdio + Streamable HTTP
- Subagents, permission gates, hierarchical tracing, a grader library,
  POSIX rlimit sandbox baseline, five-axis run budgets

Things that surprised me while building:

1. The most valuable tests were failure demos. Watching last-N context
   silently drop an instruction, or a summarizer paraphrase away an exact
   code token, teaches more than any diagram.
2. "Errors as observations" (tool failures become ERROR strings the model
   can read) eliminates an entire class of crash bugs.
3. Our own security suite found real holes during development — e.g. grep
   could read .env.production because protection matched exact names only.

Intentionally NOT abstracted: the JSON-RPC frames of MCP, the SSE delta
protocol, BM25 math, the validator. That's the point.

Feedback I'd love: gaps in the mental model, chapters that feel uneven,
and whether the offline-deterministic approach works for how you learn.
Happy to dig into any mechanism in the comments.

Repo + docs in the link. MIT-of-the-world note: Apache-2.0, zero runtime deps.
