# Changelog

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
