# Roadmap

Status markers: ✅ available · 🚧 planned. Nothing here is claimed as done
before it exists in the repository with tests.

## v0.1 — Foundations (this release) ✅

- Provider-independent LLM layer (FakeLLM + OpenAI-compatible HTTP client)
- Tool calling from scratch (schema, registry, validation, error-as-observation)
- Agent loop with max-turns, traces, event hooks
- Context engineering: budgets, truncation, summarization
- Coding agent (workspace tools, allow-listed shell, diffs, todos)
- Planning + verification gates with bounded repair rounds
- Deterministic eval harness
- Memory layers (working, persistent JSON, project instructions)
- RAG from scratch (chunking, BM25, hashing embeddings, retrieval eval)
- Deep research agent (verbatim-evidence enforcement, citation firewall)
- Browser agent (DOM state, StaticDriver; optional Playwright driver)

## v0.2 — Protocols and scale ✅ *(delivered in mastery pass)*

- MCP client + server from scratch against spec `2026-07-28`
  (stateless core, server/discover, MRTR w/ HMAC requestState,
  Streamable HTTP mirrored headers/base64 sentinels, stdio framing)
- Subagents: scoped toolsets, explicit context isolation, provenance records
- Parallel tool execution within one turn (order-preserving) and parallel
  subagent runner (bounded workers, per-child timeout, failure isolation)
- Human-in-the-loop approvals: policy rules + approver protocol + audit log
- Process-hygiene sandbox: POSIX rlimits baseline with honest isolation
  boundary; strong-backend detection (bwrap/nsjail/docker)

## v0.3 — Robustness and safety ✅ *(core delivered in mastery pass)*

- Prompt-injection resistance: `<untrusted_evidence>` wrapping, citation
  firewall, uncited-sentence dropping, abstention — all tested against an
  adversarial corpus page
- Adversarial security suite (`tests/security/`) mapping every advertised
  defense to an attacking test; `.env*` glob protection; gated remote tools
- Hierarchical tracing (`byoa.trace`) with scrubbing + JSON export +
  `byoa-trace` viewer; OpenTelemetry adapter remains optional/future
- Cost/latency accounting: usage accumulation on model spans; five-axis
  RunBudget with `budget_exceeded` stop reason
- CompletionCache (temperature-0 only) + SearchResultCache TTL policy;
  side-effecting tools never cached (documented invariant)

## v0.4 — Retrieval at production quality 🚧

- Real embedding backends behind the existing `EmbeddingProvider` protocol
  (`OpenAICompatEmbedder` included; provider keys opt-in)
- Codebase indexing: symbol extraction, AST-aware chunking for Python
- Hybrid retrieval: BM25 ⊕ dense with reciprocal-rank fusion
- Incremental re-indexing and document versioning

## v0.5 — Multi-agent systems 🚧

- Multi-agent orchestration patterns: orchestrator–workers, debate, blackboard
- Inter-agent message protocols and shared task boards
- Browser vision agents (screenshot observation) alongside DOM agents
- Computer-use style action spaces (mouse/keyboard abstractions)

## v0.6+ — Frontier topics 🚧

*(evaluation framework, permissions, tracing, sandbox baseline, budgets, and
the integrated ReferenceAgent capstone were pulled forward into the mastery
pass — see docs/MASTERY.md)*

- Long-context strategies vs RAG: measurement chapter
- Voice agents (streaming ASR/TTS pipelines)
- Multimodal agents beyond browser screenshots
- Agent evaluation deep-dive: rubric grading, pairwise LLM judges, contamination
- Cost/latency optimization case studies on this repo's own flagships

## Non-goals

- Becoming a framework or application platform — the code exists to be read.
- Replacing provider SDKs where they are the right tool; we teach what they replace.
- Benchmarks claims against external agent suites (we may link, not boast).
