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

## v0.2 — Protocols and scale 🚧

- MCP client from scratch (stdio transport, tool/resource discovery)
- MCP server exposing this repo's own tools
- Subagents: parent/child loops with scoped toolsets and budgets
- Parallel tool execution within one turn (with ordering guarantees in traces)
- Human-in-the-loop approvals: interactive permission prompts for shell/FS
- Sandboxed command execution options (containers as opt-in)

## v0.3 — Robustness and safety 🚧

- Prompt injection defenses for retrieved content and web pages
  (spotlighting, instruction/data separation, canary tokens)
- Agent security chapter: untrusted-content threat models end-to-end
- Tracing export (OpenTelemetry-compatible spans from Trace events)
- Observability: cost/latency accounting per run using real usage fields
- Caching layer: exact-match response cache + prefix-aware prompt caching notes

## v0.4 — Retrieval at production quality 🚧

- Real embedding backends behind the existing `Embedder` protocol (provider APIs)
- Codebase indexing: symbol extraction, AST-aware chunking for Python
- Hybrid retrieval: BM25 ⊕ dense with reciprocal-rank fusion
- Incremental re-indexing and document versioning

## v0.5 — Multi-agent systems 🚧

- Multi-agent orchestration patterns: orchestrator–workers, debate, blackboard
- Inter-agent message protocols and shared task boards
- Browser vision agents (screenshot observation) alongside DOM agents
- Computer-use style action spaces (mouse/keyboard abstractions)

## v0.6+ — Frontier topics 🚧

- Long-context strategies vs RAG: measurement chapter
- Voice agents (streaming ASR/TTS pipelines)
- Multimodal agents beyond browser screenshots
- Agent evaluation deep-dive: rubric grading, pairwise LLM judges, contamination
- Cost/latency optimization case studies on this repo's own flagships

## Non-goals

- Becoming a framework or application platform — the code exists to be read.
- Replacing provider SDKs where they are the right tool; we teach what they replace.
- Benchmarks claims against external agent suites (we may link, not boast).
