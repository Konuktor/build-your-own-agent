# AGENTS.md — instructions for coding agents working in this repository

Build Your Own Agent is an executable course: readers learn agent mechanisms by
building them. When you (an AI coding agent) modify this repository, you are
modifying teaching material. Optimize for a learner reading the diff six months
from now.

## Project philosophy (non-negotiable)

1. **From first principles.** Implement mechanisms; do not import them.
   No LangChain/CrewAI/AutoGen/LlamaIndex or similar frameworks as core deps.
   Runtime dependencies stay at zero; justify every new dependency in the PR.
2. **No fake anything.** No invented outputs, benchmarks, screenshots,
   testimonials, or "expected results" you have not actually produced by
   running code. If a claim needs evidence you lack, leave it out.
3. **Errors are observations.** Tool failures return `ERROR: ...` strings to
   the model; the loop never crashes on tool bugs. Preserve this invariant.
4. **Security baseline.** Workspace path containment, protected files
   (`.env`), allow-listed shell with sanitized child env and timeouts. Any
   change that weakens these must update `SECURITY.md` and will be scrutinized.
5. **Determinism first.** Tests, evals, and chapter demos run offline on
   `FakeLLM` + local fixtures. CI must never require API keys, paid services,
   live websites, or external databases.

## Layout map

- `src/byoa/` — the package: `llm/`, `tools/`, `agent/`, `context/`,
  `memory/`, `retrieval/`, `research/`, `browser/`, `evals/`, `cli/`.
- `chapters/00..09/` — course content: `README.md` + `step_*.py` + `final.py`.
  Every script must exit 0 from repo root without network.
- `tests/` — pytest suite mirroring the package; browser fixtures under
  `tests/fixtures/site/`.
- `examples/demo_repo/` — fixture repository for coding-agent demos.
- `docs/`, `ROADMAP.md`, `SECURITY.md` — see those files before changing scope.

## Build / test / lint commands

```bash
pip install -e ".[dev]"     # setup (uv works too)
pytest                      # tests (deterministic, offline)
ruff check .                # lint (E,F,W,I,UP,B @ line 100)
mypy                        # type check src/ (disallow_untyped_defs)
python -m build             # package validation when packaging changes
python scripts/run_evals.py # deterministic agent evals
```

Optional: `pip install -e ".[browser]" && playwright install chromium`
enables `tests/test_browser_playwright.py`; it must skip cleanly without it.

## Quality expectations

- Typed public functions (`disallow_untyped_defs` is enforced for `src/`).
- Chapter steps are progressive: each teaches exactly one idea; avoid
  duplication between steps; `final.py` composes them.
- READMEs teach mechanisms (what the model receives/sends, how parsing and
  execution work, failure modes) rather than vocabulary.
- Diagrams (ASCII/Mermaid) where they aid understanding.
- Update `CHANGELOG.md` for user-visible changes; `ROADMAP.md` distinguishes
  ✅ shipped from 🚧 planned. Never mark planned work as done.

## Verification required before you claim completion

Run and pass, at minimum:

```bash
pytest && ruff check . && mypy
```

Plus, for chapter changes: execute every touched `step_*.py`/`final.py`.
For packaging changes: `python -m build`. Report exact commands and outcomes.
Do not describe work as complete if any gate fails.

## Teaching principles to preserve

- Show the round trip: MODEL → tool_call → HOST validates/executes → TOOL →
  observation → MODEL. Never hide it behind abstractions.
- Failure modes are content: document what breaks and why the design contains it.
- Honest limitations belong in prose next to the feature (e.g., the toy
  embedder's lexical-only similarity).
