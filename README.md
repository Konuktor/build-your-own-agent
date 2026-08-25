# Build Your Own Agent

**Build the AI tools everyone uses — from first principles.**

```text
LLM call → tool calling → agent loop → context engineering →
coding agent → planning & verification → memory → RAG →
deep research → browser agent
```

An open-source, executable course: every concept is learned by implementing
it yourself, in a repository where all 10 chapters run offline and every line
of agent infrastructure is testable without an API key.

---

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

Future work (MCP clients/servers, subagents, multi-agent, vision browser,
prompt-injection defenses…) lives explicitly in [ROADMAP.md](ROADMAP.md) as
🚧 planned — never faked as done.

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
python scripts/run_evals.py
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
