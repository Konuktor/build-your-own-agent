# Changelog

## [1.0.0-mastery] - 2026-08-26

### Added (mastery pass)

- LLM layer: typed error taxonomy with retryability, bounded RetryPolicy with
  injectable sleep, StreamEvent protocol incl. tool-call argument fragments,
  Capabilities model, FakeLLM dynamic callables/error injection/ScriptedStream/
  usage totals, finish reasons + raw metadata.
- Tools: ToolResult kind taxonomy (7 kinds), execute_many parallel execution
  (order-preserving), tool-name validation, annotations metadata, documented
  JSON-Schema subset (+bounds keywords).
- Runtime: RunLimits guards — max_tool_calls, wall clock (injectable),
  consecutive-error budget, repetition detector, cancellation hook,
  budget_exceeded stop reason via BudgetTracker.
- Context: strategy family (full/last-N/middle-out/token-budget/summarize/
  importance-pins/relevance-select) with sentinel-fixture evaluation and
  scripts/run_context_eval.py measured table.
- Coding agent: symbol_search/repo_summary/vcs_snapshot tools; shell
  metacharacter injection guard; CRLF-exact edits; 200k edit guard; fixture
  projects + run_coding_evals.py.
- Planning: PlanTask DAG w/ topological validation; FileVerifier,
  StructuredOutputVerifier, CallbackVerifier; AttemptRecord repair tracking;
  objective-verifier enforcement (claim != verification).
- Memory: namespaces, provenance, TTL, transparent conflict outcomes, labeled
  recall + compose_system_prompt boundary; retrieval hit@1 eval.
- RAG: Document/Chunk provenance model; Ingestor (md/txt/html/json, dedup);
  heading-aware + recursive chunking with offsets; EmbeddingProvider protocol
  + OpenAICompatEmbedder; filtered/persistable EmbeddingIndex; RRF hybrid;
  rerankers; query transforms w/ drift counterexamples; dedupe; context
  packing in <untrusted_evidence>; GroundedAnswerer (citation firewall,
  abstention); Recall/Precision/HitRate/MRR/nDCG metrics;
  scripts/run_rag_eval.py ablation; byoa-rag CLI.
- Research: source hashes+timestamps; evidence query provenance; claim status
  enum + Disagreements section; SafeHttpFetcher SSRF guards.
- Browser: epoch-based stale-ref detection; back/wait/extract/navigate;
  ACTION_RISK classes; similar-buttons + JS-dynamic fixtures.
- MCP `2026-07-28`: JSON-RPC core w/ required _meta; stateless server
  (discover/tools/resources/prompts); MRTR InputRequiredResult with HMAC
  requestState integrity; stdio framing; Streamable HTTP mirrored headers,
  base64 sentinels, -32020 HeaderMismatch; BYOA tool bridge.
- Subagents/handoffs/parallel runner; permission gates (policy rules,
  approvers, allow_once, audit log, GatedToolRegistry); hierarchical tracing
  (`byoa.trace`, byoa-trace CLI); grader library + suite registry +
  compare_evals.py regression gate; LocalSubprocessSandbox w/ POSIX rlimits;
  five-axis RunBudget; ReferenceAgent capstone (scripts/run_capstone.py).
- Security: tests/security adversarial suite mapping every advertised defense
  to an attacking test. Fixed real issues: .env* grep leak; unverified planner
  consuming executor turns; missing gated path for untrusted remote tools.

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and versions follow [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-08-25

Initial public release of the course repository.

### Added

- Provider-independent LLM layer: `FakeLLM` (scripted, deterministic) and an
  OpenAI-compatible HTTP client implemented with the standard library.
- Tool system: schemas, registry, a small JSON-Schema-subset validator,
  workspace-contained filesystem tools, allow-listed shell tool with timeouts
  and sanitized child environments, todo/task list tools.
- `AgentLoop` with max-turn protection, execution traces, and event hooks;
  context engineering (`ContextManager`: truncation, eviction, summarization).
- Chapter 04 flagship: coding-agent assembly (`CodingAgent`) plus CLI
  (`byoa-agent`), demo repository under `examples/demo_repo`.
- Chapter 05 flagship: planning (`make_plan`, robust JSON parsing) and
  verification gates (`CommandVerifier`, `DiffVerifier`, `SelfCheckVerifier`)
  orchestrated by `VerifiedAgent` with bounded repair rounds.
- Deterministic evaluation harness with five example tasks and metrics
  (task success, turns, tool errors).
- Memory layers: working memory, persistent JSON memory with keyword/recency
  search exposed as agent tools, project-instruction loader.
- Retrieval from scratch: paragraph-aware chunking with overlap, full BM25,
  deterministic hashing embeddings + cosine index, labeled evaluation fixtures
  including a documented vocabulary-mismatch failure case.
- Chapter 08 flagship: deep research pipeline separating sources, evidence
  (verbatim-quote enforced), claims, and citations; reports rendered only from
  validated claims; explicit insufficient-evidence outcomes.
- Chapter 09 flagship: browser agent over structured page state with stable
  element refs; dependency-free `StaticDriver` plus optional Playwright driver
  behind one protocol; local fixture site; no live-web tests.
- OSS hygiene: Apache-2.0 license, contributing guide, security policy with
  threat model, code of conduct, issue/PR templates, CI (ruff, mypy, pytest,
  build), `.opencode` skills and commands, `AGENTS.md`.
