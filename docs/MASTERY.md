# Mastery Tracker

Statuses: ⬜ not started · 🔄 in progress · ✅ verified (gate passed) · ⚠️ known limitation

A section is ✅ only after: audit → research → implementation → tests →
failure demos → evals (where measurable) → docs → E2E run → gate commands green.

| Section                          | Audit | Implementation | Tests | Evals | Docs | E2E |
|----------------------------------|-------|----------------|-------|-------|------|-----|
| 00 LLM Fundamentals              | ✅    | ✅             | ✅    | n/a   | ✅   | ✅  |
| 01 Tool Calling                  | ✅    | ✅             | ✅    | ✅*   | ✅   | ✅  |
| 02 Agent Runtime                 | ✅    | ✅             | ✅    | ⚠️    | ✅   | ✅  |
| 03 Context Engineering           | ✅    | ✅             | ✅    | ✅    | ✅   | ✅  |
| 04 Coding Agent                  | ✅    | ✅             | ✅    | ✅    | ✅   | ✅  |
| 05 Planning + Verification       | ✅    | ✅             | ✅    | ✅*   | ✅   | ✅  |
| 06 Memory                        | ✅    | ✅             | ✅    | ✅    | ✅   | ✅  |
| 07 RAG                           | ✅    | ✅             | ✅    | ✅    | ✅   | ✅  |
| 08 Deep Research                 | ✅    | ✅             | ✅    | ✅*   | ✅   | ✅  |
| 09 Browser Agent                 | ✅    | ✅             | ✅    | n/a   | ✅   | ✅  |
| 10 MCP From Scratch              | ✅    | ✅             | ✅    | n/a   | ✅   | ✅  |
| 11 Subagents + Handoffs          | ✅    | ✅             | ✅    | ⚠️    | ✅   | ✅  |
| 12 Parallel Agents               | ✅    | ✅             | ✅    | n/a   | ✅   | ✅  |
| 13 Permissions / HITL            | ✅    | ✅             | ✅    | n/a   | ⚠️   | ✅  |
| 14 Tracing + Observability       | ✅    | ✅             | ✅    | n/a   | ⚠️   | ✅  |
| 15 Evaluation Framework          | ✅    | ✅             | ✅    | ✅    | ⚠️   | ✅  |
| 16 Agent Security                | ✅    | ⬜             | ⬜    | n/a   | ⬜   | ⬜  |
| 17 Sandboxing                    | ✅    | ✅             | ✅    | n/a   | ⚠️   | ✅  |
| 18 Cost/Latency/Caching/Budgets  | ✅    | ✅             | ✅    | ⚠️    | ⚠️   | ✅  |
| 19 ReferenceAgent Capstone       | ⬜    | ⬜             | ⬜    | ⬜    | ⬜   | ⬜  |

## Baseline recorded at start of mastery pass

- commit `c6b60aa`
- pytest: 157 passed
- ruff: clean · mypy: clean (42 source files)
- build: sdist+wheel OK · evals: 100% (5 tasks)

## Gate log

### S00 LLM Fundamentals — PASS
- Added: errors taxonomy (7 typed errors + retryability predicate),
  RetryPolicy/run_with_retries with injected sleep, StreamEvent protocol
  (text_delta/tool_call_delta/finish) incl. tool-arg fragment accumulation,
  Capabilities model, FakeLLM error injection + ScriptedStream + usage totals,
  finish_reason + raw metadata on LLMResponse, Retry-After parsing.
- Failure demos: step_04 (taxonomy + bounded retry), malformed SSE /
  disconnect / timeout tests.
- Gate: tests/test_llm_gate.py — user → 429 → retry → tool call → registry
  execution → observation → final; usage 42in/10out asserted.
- pytest/ruff/mypy green after section.

### S01 Tool Calling — PASS
- Added: ToolResult(kind) taxonomy (7 kinds), execute_result/execute_many
  (ThreadPool, order-preserving, barrier-proven overlap), name validation
  ([a-zA-Z0-9_-]{1,64}), annotations metadata, documented schema subset
  (+maxLength/min-max/minItems/maxItems), loop integration for multi-call turns.
- Evals: deferred to Section 15 framework (marked ⚠️ here; tool-sequence
  grader arrives there).
- Gate: pytest/ruff/mypy green; chapter step_04 runs concurrently+ordered.

### S02 Agent Runtime — PASS
- Added: RunLimits (max_tool_calls, wall_time_s, max_consecutive_tool_errors,
  repeat_window), should_cancel hook, injected clock, distinct stop_reasons
  (completed/max_turns/max_tool_calls/time_budget/error_budget/
  repetition_detected/cancelled), mid-batch cap with NOTICE observation.
- Failure demos: final.py --failure-mode repetition|error_budget (run live);
  guard tests incl. thread-based cancellation and injected-clock time budget.
- Evals: deferred to Section 15 (runtime metrics recorded there).
- Gate: pytest/ruff/mypy green.

### S03 Context Engineering — PASS
- Added: strategy family (full-history, last-N, middle-out, token-budget,
  +summarization, importance-pins, relevance-selection via BM25), sentinel
  fixture conversations (French instruction / ORBIT-7 key fact / noise),
  eval harness + scripts/run_context_eval.py producing the measured table
  (asserted in-script), canonical-vs-view invariant test, failure gallery step.
- Measured (77-msg fixture, budget 1200): full=2985tok OVER; last-n loses both
  sentinels; pins rescue ORBIT-7 but not unpinned French; relevance keeps all
  at 68 tokens.
- E2E: run_context_eval.py + step_06_failure_gallery.py executed.

### S04 Coding Agent — PASS
- Added: symbol_search/repo_summary/vcs_snapshot tools; shell injection guard
  (metacharacters outside quotes refused; quoted scope documented as NOT a
  sandbox); CRLF-exact file IO (no silent newline normalization); 200k-char
  edit guard; fixture projects (bugfix, config-bug, refactor) + deterministic
  coding evals (scripts/run_coding_evals.py, 3/3 pass, zero tool errors).
- Real bug found & fixed by the guard during development: our own scripted
  task used 'cd X && ...' and was DENIED — switched to workspace cwd.
- Gate: pytest(230)/ruff/mypy green; run_coding_evals.py executed.

### S05 Planning + Verification — PASS
- Added: PlanTask(id, description, depends_on) DAG w/ eager topological
  validation (unknown deps + cycles raise), FileVerifier, mechanically-parsed
  StructuredOutputVerifier, CallbackVerifier, AttemptRecord per repair round,
  construction guard: self-check-only configs rejected (claim != verification).
- Evals: gate metrics land in Section 15 framework.
- Gate: pytest(242)/ruff/mypy green; repair-tracking test executes a real
  two-attempt flow with recorded failed gates.

### S06 Memory — PASS
- Added: namespaces, per-note provenance (source), TTL w/ lazy purge,
  RememberOutcome transparent conflicts surfaced in tool output, labeled
  recall ('[memory] ...') + compose_system_prompt() boundary (memory never
  enters system slot), search_memory tool, measured hit@1 eval (4/4 lexical
  fixture) + documented vocabulary-mismatch failure case.
- E2E: step_04_conflicts_and_poisoning.py executed (conflict shows previous
  value; TTL expiry; poison stays out of prompt).
- Gate: pytest/ruff/mypy green.

### S07 RAG — PASS
- Added: Document/Chunk provenance model (content-hash ids, offsets, heading,
  metadata); Ingestor (md/txt/html/json, UTF-8 strict, sha dedup, empty/
  unsupported reported); chunking upgrades (heading-aware, recursive cascade,
  offsets); EmbeddingProvider protocol (+OpenAICompat embedder, opt-in);
  EmbeddingIndex filters+save/load; RRF fusion (HybridRetriever); rerankers
  (noop/lexical/LLM); query transforms w/ tested drift counterexample;
  retrieval-side dedupe; context packing in <untrusted_evidence>; Grounded-
  Answerer (citation validation, uncited-sentence drop, abstention);
  metrics Recall/Precision/HitRate/MRR/nDCG; ablation runner (measured table,
  determinism asserted); byoa-rag CLI (ingest/search/ask/eval).
- Measured ablation: Hybrid best (Recall .917, MRR .917, nDCG .910); BM25
  loses vocabulary-mismatch query (.583) — documented.
- E2E: chapters/07 final.py full pipeline + step_05 failure gallery +
  scripts/run_rag_eval.py executed.

### S08 Deep Research — PASS
- Added: Source.retrieved_at + content hash; Evidence.query provenance;
  ClaimStatus enum (supported/partially_supported/contradicted; 'unsupported'
  never accepted from model) with fallback on invalid labels; Disagreements
  report section; SafeHttpFetcher with DNS-resolved SSRF guards (loopback/
  private/link-local/scheme), mocked-getaddrinfo tests.
- Real bug found: '### Sources disagree' contained substring '## Sources',
  truncating citation validation — fixed anchor to newline-delimited heading.
- Evals: fixture matrix (easy/conflict/duplicate/missing/malicious/fabricated)
  in test_research_deep.py. Live search adapters remain future work.
- Gate: pytest(300)/ruff/mypy green; chapter scripts pass.

### S09 Browser — PASS
- Added: PageState.epoch + StaleElementError (explicit stale-ref detection in
  both drivers); back/wait/extract/navigate actions; ACTION_RISK classes
  (read_only vs state_changing) feeding Section 13 gates; similar-buttons and
  JS-dynamic fixtures; PlaywrightDriver protocol parity (epoch checks,
  extract/back/wait) verified on real Chromium.
- Gate: pytest(316)/ruff/mypy green incl. browser suite (34 tests, dynamic
  tests run where Chromium installed, skip cleanly otherwise).

### S10 MCP — PASS
- Research: fetched official spec pages (transports, patterns, MRTR,
  server/discover, tools/resources/prompts, Streamable HTTP) for revision
  2026-07-28; implementation matches current normative surface (stateless
  core, _meta, discover, MRTR, mirrored headers, base64 sentinel).
- Added: src/byoa/mcp/{messages,server,client,stdio,http}.py; chapter 10;
  docs/architecture/mcp.md.
- Tests: message layer, dispatch (incl. tampered requestState rejection),
  in-process client MRTR, stdio subprocess E2E (discover→call→MRTR→shutdown),
  HTTP contract E2E (header matrix incl. -32020/-32601/405/403/base64).
- E2E executed: both transports run real processes/sockets locally.

### S11+S12 Subagents / Parallel — PASS
- Added: src/byoa/agent/subagents.py (SubagentSpec w/ tool scoping + handoff,
  DelegationRecord provenance, Orchestrator delegate/as_tool/run_with_handoffs,
  run_parallel with max_workers, per-child timeout, failure isolation, order
  preservation); optional llm_for per-role model routing; FakeLLM dynamic
  zero-arg callable items (barrier-proven concurrency tests).
- Docs: docs/architecture/subagents.md.
- Gate: pytest(362)/ruff/mypy green.

### S13 Permissions — PASS
- Added: src/byoa/security/permissions.py — Rule-based policy (kind/risk
  wildcards), Decision vocabulary (allowed/denied + allow_once non-sticky),
  Approver protocol (cli_approver reference + test doubles), PermissionGate
  with audit log, GatedToolRegistry turning denials into
  permission_denied observations; annotation-driven risk levels; browser
  ACTION_RISK vocabulary shared.
- Docs note: full chapter prose lands in the docs rewrite pass (⚠️).
- Gate: pytest(371)/ruff/mypy green.

### S14 Tracing — PASS
- Added: byoa/trace Tracer/Span/SpanHandle (kinds agent/model/tool/handoff/
  guardrail/custom; wall+mono timing via injectable clock; ok/error/cancelled
  statuses; secret-key scrubbing); AgentLoop integration (agent-run root,
  per-request model spans w/ token usage, per-call tool spans w/ error status);
  JSON export/import; byoa-trace CLI (show tree + summary).
- Docs note: observability prose lands in docs rewrite pass (⚠️).
- Gate: pytest(380)/ruff/mypy green.

### S15 Evaluation Framework — PASS
- Added: graders.py (ExactMatch, Contains, RegexMatch, NumericClose,
  StructuredOutput, ToolSequence subsequence matcher, NoToolErrors,
  CitationValidity, FileState, Custom) with TaskSpec.graders integration
  (all-must-pass; legacy check still supported); suites.py registry
  (tool-use/coding/retrieval/security) wired into run_evals.py --suite;
  custom_runner escape hatch for pipeline-managed tasks;
  scripts/compare_evals.py regression gate (exit 1 on regressions, verified
  with simulated regression).
- Docs note: eval taxonomy prose lands in docs rewrite pass.
- Gate: pytest(396)/ruff/mypy green.

### S16 Agent Security — PASS
- Added tests/security/ adversarial suite (15 threat rows in
  docs/architecture/security.md, each mapped to attacking tests).
- REAL vulnerabilities found & fixed by this suite:
  1) .env.production readable via grep (protected patterns now glob .env.*,
     enforced in resolve AND grep content scan)
  2) untrusted MCP tools executed without gate (test now proves the Section-13
     permission gate blocks bridged read_env before execution).
- Gate: pytest(415)/ruff/mypy green.

### S16 Agent Security — PASS
- Added tests/security/ adversarial suite (15 threat rows in
  docs/architecture/security.md, each mapped to attacking tests).
- REAL vulnerabilities found & fixed by this suite:
  1) .env.production readable via grep (protected patterns now glob .env.*,
     enforced in resolve AND grep content scan)
  2) untrusted MCP tools executed without gate (test proves the Section-13
     permission gate blocks bridged read_env before execution).
- Gate: pytest(415)/ruff/mypy green.

### S17 Sandboxing — PASS
- Added: src/byoa/security/sandbox.py — Sandbox protocol, LocalSubprocess-
  Sandbox (sanitized env, cwd pin, timeout, output cap; POSIX RLIMIT_CPU/AS/
  FSIZE via preexec), detect_strong_sandbox() (bwrap/nsjail/docker probe),
  StrongSandboxUnavailable documented. Honest boundary stated in module
  docstring AND asserted by a source-inspection test.
- Real issue found: RLIMIT_NPROC is per-user and broke forking on shared
  machines — removed with explanatory comment.
- Docs note: full sandbox chapter prose lands in docs rewrite pass (⚠️).
- Gate: pytest(422)/ruff/mypy green.

### S18 Budgets/Caching — PASS
- Added: src/byoa/budget (RunBudget on 5 axes, BudgetTracker w/ injected
  clock + snapshot; CompletionCache refusing temperature!=0 hits;
  SearchResultCache with TTL clock; documented never-cache-tool-results
  policy pinned by test). AgentLoop integration: budget_tracker emits
  'budget_exceeded' stop reason pre-turn using real usage accumulation.
- Real bug found: usage was only recorded when a tracer span existed —
  recording moved out of the span guard.
- Docs note: economics prose lands in docs rewrite pass (⚠️).

### S19 Capstone — PASS
- Added: src/byoa/capstone (run_reference_agent) + tests/test_capstone.py +
  scripts/run_capstone.py; fixture project capstone/ (AGENTS.md, docs/,
  NOTES.md, app/settings/tests/VERSION).
- Integrated steps executed offline: instructions -> repo search -> RAG w/
  citation -> typed plan w/ deps -> subagent delegation -> MCP tool bridge ->
  edit -> deliberate failing gate (error span) -> repair -> 4 objective
  verifications pass -> full trace export. Deterministic across runs.
- Real design bug found: VerifiedAgent planned with the executor's LLM,
  silently consuming its first scripted turn — fixed via planner_llm param.

### S19 Capstone — PASS
- Added: src/byoa/capstone (run_reference_agent) + tests/test_capstone.py +
  scripts/run_capstone.py; fixture project capstone/.
- Integrated steps executed offline: instructions -> repo search -> RAG w/
  citation -> typed plan w/ deps -> subagent delegation -> MCP tool bridge ->
  edit -> deliberate failing gate (error span) -> repair -> 4 objective
  verifications pass -> full trace export. Deterministic across runs.
- Real design bug found: VerifiedAgent planned with the executor's LLM,
  silently consuming its first scripted turn — fixed via planner_llm param.

---

## FINAL VERIFICATION (mastery pass complete)

- git: clean tree, `git diff --check` clean
- ruff: All checks passed · mypy: Success in 76 source files
- pytest: **435 passed** (dev venv incl. Playwright-Chromium runs);
  fresh-install venv: **430 passed, 3 skipped** (browser extra absent)
- build: sdist+wheel OK from clean dist/
- evals: tool-use+retrieval+security suites 100% (8 tasks); coding 100% (3);
  context + rag ablations regenerate deterministically; capstone success
- E2E executed explicitly: coding-agent, RAG, research, browser(static),
  browser(Playwright/Chromium), MCP stdio, MCP HTTP, multi-agent parallel,
  security suite, capstone
- chapter smoke loop: every chapters/**/*.py exits 0 offline
- final audit: no TODO/FIXME/HACK/dummy leftovers (Protocol
  NotImplementedError bases and fixture-string 'TODO' are intentional;
  verified manually)

✅* = measured via the Section-15 grader/suite framework delivered later in
the same pass (tool-sequence/citation/retrieval graders now cover these).

V1_READY=YES

---

## RELEASE HARDENING PASS (v1.0.0)

- Baseline re-verified at abd5b57 (435 passed, ruff/mypy/build/evals green).
- Golden demo added (examples/golden_demo) + stability test; surfaced and
  fixed a default-MEDIUM-risk denial for plain reads in the demo policy.
- README hero rebuilt; docs/cli.md added; all four CLIs --help verified.
- RAG: dataset v2 (24 docs / 34 queries across 8 categories incl. distractor,
  answer-absent, boundary-split, duplicate-source) with doc-level nDCG fix;
  honest label 'local educational retrieval evaluation'.
- MCP conformance statement written against fetched 2026-07-28 spec pages;
  interop vs external SDKs explicitly marked untested.
- provider_smoke.py (opt-in live checks; SKIPPED without credentials);
  smoke_chapters.py runner (all chapters PASS).
- Red-team pass v1: three real gaps found & fixed (.env* grep leak; deep-
  traversal test math; ungated remote MCP tools) + subagent escalation tests.
- Packaging: version -> 1.0.0 everywhere; wheel contents inspected (no
  tests/fixtures in wheel); wheel-install venv ran import + 4 CLIs + golden
  demo + rag flow. CITATION.cff + dependabot.yml added.
- Release materials: CHECKLIST.md, v1.0.0.md notes, github-settings.md,
  social-preview.md spec.
- Final battery re-run clean: ruff/mypy/pytest(439)/evals/chapter-smoke/
  capstone/wheel.
