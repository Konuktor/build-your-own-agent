# Build Your Own Agent

**Build the AI systems everyone uses — from first principles.**

No framework magic. No hidden orchestration. Every mechanism — tool calling,
the agent loop, RAG, MCP, permissions, evals — implemented by hand,
deterministically tested, and runnable **without an API key**.

```text
LLM → Tools → Agent Loop → Context → Coding Agent → Memory + RAG
    → Deep Research → Browser Agent → MCP → Subagents
    → Permissions + Tracing + Evals → Reference Agent
```

```mermaid
flowchart LR
    A[LLM] --> B[Tools]
    B --> C[Agent Loop]
    C --> D[Context]
    D --> E[Coding Agent]
    E --> F[Memory + RAG]
    F --> G[Deep Research]
    G --> H[Browser]
    H --> I[MCP]
    I --> J[Subagents]
    J --> K[Security + Evals]
    K --> L[[Reference Agent]]
```

## Quick start — 60 seconds, zero credentials

```bash
git clone https://github.com/build-your-own-agent/build-your-own-agent.git
cd build-your-own-agent

python -m venv .venv && source .venv/bin/activate
pip install -e .

# the golden demo: a coding agent finds and fixes a bug, fully offline
python examples/golden_demo/run_demo.py
```

Expected output (real, generated — see
[examples/golden_demo/EXPECTED_OUTPUT.txt](examples/golden_demo/EXPECTED_OUTPUT.txt)):

```text
[plan] inspect calculator implementation; fix divide() ...
[search] grep 'def divide'
[read]  calc.py
[edit]  calc.py
[test]  pytest
[verify] PASS (exit 0)
...
Task completed in 8 steps.
```

## What you will build

✅ Tool-calling runtime · ✅ autonomous agent loop with runaway protection ·
✅ context engine · ✅ coding agent · ✅ planning + verification gates ·
✅ persistent memory · ✅ RAG pipeline (BM25 + embeddings + fusion) ·
✅ deep-research agent with citation firewall · ✅ browser agent ·
✅ MCP client & server (`2026-07-28`) · ✅ subagents & parallelism ·
✅ permission system · ✅ hierarchical tracing · ✅ evaluation harness ·
✅ integrated **Reference Agent** capstone.


## What this is

A progressive, code-first curriculum for AI engineers. You start with a raw
HTTP call to a language model and end having built three flagship systems:

1. **a coding agent** that inspects, edits, runs, and verifies work in a repo;
2. **a deep research agent** whose every claim traces to a verbatim quote in a fetched source;
3. **a browser agent** that observes pages as structured state and acts on them.

Along the way you implement — yourself, not behind a framework — tool calling,
the agent loop, context budgeting, planning with verification gates, memory,
and retrieval (BM25 from scratch, embeddings pipeline).

### What this is *not*

- not an `awesome-*` list or prompt collection;
- not a wrapper around LangChain/CrewAI/AutoGen (the core has **zero runtime dependencies**);
- not a clone of Claude Code, Cursor, Perplexity, or any product;
- no fake outputs: everything advertised runs, and CI proves it.

## Why it exists

Agent frameworks are useful, but they hide the ~500 lines of mechanism that
make agents work. If you have ever wondered *what actually happens* between
"the model decides to call a tool" and "the tool result is back" — this repo
answers by building it with you. You understand agents when you can build one.

## Learning path

```mermaid
flowchart TD
    A["00 · First LLM Call<br/>messages · roles · tokens"] --> B["01 · Tool Calling<br/>schema · registry · validation"]
    B --> C["02 · The Agent Loop<br/>observe→reason→act·max_turns"]
    C --> D["03 · Context Engineering<br/>budgets · truncation · summaries"]
    D --> E["04 · 🚩 Coding Agent<br/>files · shell policy · todos"]
    E --> F["05 · Planning & Verification<br/>plan gates · test loops"]
    F --> G["06 · Memory<br/>working · persistent · instructions"]
    G --> H["07 · RAG From Scratch<br/>chunking · BM25 · embeddings"]
    H --> I["08 · 🚩 Deep Research<br/>claims ← evidence ← sources"]
    I --> J["09 · 🚩 Browser Agent<br/>DOM state · actions · drivers"]
```

| Chapter | You build | Status |
|---|---|---|
| [00 — Your First LLM Call](chapters/00-first-llm/) | provider-independent client + mini chat REPL | ✅ |
| [01 — Tool Calling From Scratch](chapters/01-tool-calling/) | schema, registry, validation, error-as-observation | ✅ |
| [02 — The Agent Loop](chapters/02-agent-loop/) | autonomous loop with max-turns & traces | ✅ |
| [03 — Context Engineering](chapters/03-context-engineering/) | token budgets, truncation, summarization | ✅ |
| [04 — Build a Coding Agent](chapters/04-coding-agent/) | workspace tools, allow-listed shell, diffs | ✅ |
| [05 — Planning & Verification](chapters/05-planning-verification/) | plan parsing, verifier gates, repair rounds | ✅ |
| [06 — Memory](chapters/06-memory/) | working/persistent memory as JSON + tools | ✅ |
| [07 — RAG From Scratch](chapters/07-rag/) | chunking, BM25, hashing embeddings, eval | ✅ |
| [08 — Deep Research Agent](chapters/08-deep-research/) | claims/evidence/citations with fabrication defense | ✅ |
| [09 — Browser Agent](chapters/09-browser-agent/) | DOM state, StaticDriver + optional Playwright | ✅ |

**Beyond the original ten chapters**, the mastery pass added first-principles
implementations documented under `docs/architecture/`:

| Area | Entry point | Highlights |
|---|---|---|
| MCP client+server (`2026-07-28`) | [chapters/10-mcp](chapters/10-mcp/) | stateless core, `server/discover`, MRTR w/ HMAC requestState, stdio + Streamable HTTP header contract |
| Subagents & handoffs | [subagents.py](src/byoa/agent/subagents.py) | tool scoping, explicit context isolation, provenance records |
| Parallel agents | `run_parallel()` | bounded workers, per-child timeout, failure isolation |
| Permissions / HITL | [permissions.py](src/byoa/security/permissions.py) | policy rules, allow_once, audit log, gated registry |
| Tracing | [trace](src/byoa/trace/__init__.py) + `byoa-trace` | hierarchical spans, scrubbed attributes, JSON export |
| Eval framework | [graders.py](src/byoa/evals/graders.py) + suites | ExactMatch…ToolSequence/CitationValidity graders, regression gate |
| Security suite | `tests/security/` | adversarial tests mapped to every advertised defense |
| Sandboxing | [sandbox.py](src/byoa/security/sandbox.py) | POSIX rlimits baseline; honest allow-list ≠ sandbox boundary |
| Budgets & caching | [budget](src/byoa/budget/__init__.py) | 5-axis run budgets; temperature-gated completion cache |
| **Capstone ReferenceAgent** | [capstone](src/byoa/capstone/__init__.py) · `scripts/run_capstone.py` | instructions→RAG→plan→delegate→MCP→edit→fail→repair→verify→trace |

Remaining future work lives explicitly in [ROADMAP.md](ROADMAP.md) as 🚧 planned — never faked as done.

## Quick start

```bash
git clone https://github.com/build-your-own-agent/build-your-own-agent.git
cd build-your-own-agent

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -e ".[dev]"

pytest                             # full suite: no API key required
python chapters/00-first-llm/step_02_first_completion.py   # your first call (offline)
```

Everything runs out of the box on **FakeLLM**, a scripted deterministic model.
To use a real OpenAI-compatible provider (OpenAI, OpenRouter, Ollama, vLLM…):

```bash
export BYOA_API_KEY=sk-...
export BYOA_BASE_URL=https://api.openai.com/v1   # any compatible endpoint
export BYOA_MODEL=gpt-4o-mini

byoa-chat                                   # chat REPL (chapter 00)
byoa-agent "fix the failing test in examples/demo_repo" \
    --workspace examples/demo_repo --allow 'pytest*' --allow 'python *'
```

See [.env.example](.env.example) for the configuration surface.

## Flagship builds

| Project | Chapter entry point | Highlights |
|---|---|---|
| Coding agent | [`byoa-agent` CLI](src/byoa/cli/coding_agent.py) · [demo](chapters/04-coding-agent/final.py) | workspace containment, allow-listed shell with timeouts & sanitized env, unified-diff edits, task list, self-verification |
| Deep research | [final.py](chapters/08-deep-research/final.py) (`--fabricate` to attack it) | search/fetch protocols, quote-verbatim enforcement, claims rendered only from validated evidence, citation firewall |
| Browser agent | [final.py](chapters/09-browser-agent/final.py) (`--engine playwright`) | DOM state with stable refs, action loop, dependency-free StaticDriver + optional real Chromium |

## Architecture

One tiny abstraction per concern; each replaces something you'd otherwise
import blindly.

```text
src/byoa/
├── llm/          LLM protocol · FakeLLM · OpenAI-compatible HTTP client (stdlib)
├── tools/        Tool/Registry + JSON-Schema-subset validator
│                 Workspace-contained FS tools · ShellPolicy · todo list
├── agent/        AgentLoop + Trace · CodingAgent assembly · VerifiedAgent
├── context/      token estimation · ContextManager (truncate/evict/summarize)
├── memory/       WorkingMemory · PersistentMemory (JSON) · ProjectInstructions
├── retrieval/    chunking · BM25 from scratch · hashing embeddings · eval
├── research/     Source/Evidence/Claim models · DeepResearchAgent pipeline
├── browser/      PageState parser · StaticDriver · PlaywrightDriver · act loop
└── evals/        deterministic task harness (success/steps/tool-errors)
```

Key design decisions:

- **Provider-neutral messages.** One `Message` dataclass everywhere; vendor SDKs are optional, never required.
- **Errors are observations.** Tool failures become `ERROR: ...` strings the model can read and recover from — the loop itself never crashes on tool bugs.
- **Security by construction.** Path containment, protected files (`.env`), command allow-lists, child-process env sanitization, hard timeouts. See [SECURITY.md](SECURITY.md).
- **Determinism first.** FakeLLM + fixtures mean tests, evals, and chapter demos are reproducible and free.

## Evaluation

A tiny harness (`src/byoa/evals/`) measures our own agents on deterministic tasks:

```bash
python scripts/run_evals.py                    # core tool-use suite
python scripts/run_evals.py --suite security   # adversarial containment
python scripts/run_coding_evals.py             # fixture repos: fix/refactor/config
python scripts/run_context_eval.py             # context strategy comparison
python scripts/run_rag_eval.py                 # BM25/dense/hybrid/rerank ablation
python scripts/run_capstone.py --trace-out trace.json
python scripts/compare_evals.py base.json cand.json   # regression gate
```

```text
task                                 ok  turns  errors  stop
read-file-and-answer                yes      2       0  completed
modify-one-file                     yes      3       0  completed
recover-from-tool-error             yes      3       1  completed
...
success rate: 100% (5 tasks)
```

This is a feedback loop for architecture changes — not marketed as a scientific benchmark.

## Requirements

- Python **3.12+**
- No runtime dependencies. Optional extras: `pip install -e ".[browser]"` for the Playwright-backed browser driver.

## Contributing

Chapters must stay runnable, tested, honest, and framework-free — see
[CONTRIBUTING.md](CONTRIBUTING.md) for the chapter standards and workflow,
[ROADMAP.md](ROADMAP.md) to pick up planned work. Please read our
[Code of Conduct](CODE_OF_CONDUCT.md).

## License

[Apache License 2.0](LICENSE)
