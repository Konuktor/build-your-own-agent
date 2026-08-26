# LinkedIn launch post draft (developer-oriented)

I kept meeting engineers who use AI agents every day but had never seen the
mechanisms that make them work. Frameworks are productive — and opaque.

So I built "Build Your Own Agent": an open-source, executable course where
you implement those mechanisms yourself in Python, with zero runtime
dependencies and a fully deterministic test suite (400+ tests that run
without an API key).

What you build across 20 sections:

- a provider-neutral LLM client on stdlib HTTP (streaming, retries,
  typed error taxonomy)
- tool calling with schema validation and parallel batches
- the agent loop, with observable guards: tool budgets, repetition
  detection, cancellation
- context engineering you can measure — seven strategies evaluated against
  fixture conversations with planted facts, so silent information loss
  becomes visible
- a coding agent: search → plan → edit → run tests → repair → verify
- persistent memory, a from-scratch RAG pipeline (BM25, embeddings seam,
  reciprocal-rank fusion, citation firewall, abstention)
- deep research where evidence quotes are verified verbatim before a claim
  can exist, and contradictions between sources are surfaced explicitly
- browser automation, an MCP client+server implementing the current
  2026-07-28 specification subset, subagents, permission gates, hierarchical
  tracing, sandboxing baseline, run budgets, and an evaluation framework
  with regression gates

Two design choices I'd defend anywhere:

1. Errors are observations. Tool failures become readable ERROR strings fed
   back to the model; the loop itself never crashes on a tool.
2. Determinism first. A scripted model plus injected clocks means demos,
   evals and security tests reproduce exactly — which is also what makes
   the security suite meaningful.

Repo is Apache-2.0. The README has a one-minute offline demo if you want to
see the agent loop actually work.

Link in comments.
