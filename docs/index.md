# Documentation Index

Welcome. This directory holds reference documentation; the *teaching*
happens in [`chapters/`](../chapters/).

| Document | Contents |
|---|---|
| [architecture.md](architecture.md) | how the package fits together, layer by layer |
| [glossary.md](glossary.md) | precise definitions of terms used across chapters |
| [references.md](references.md) | primary sources behind each mechanism |

## Suggested reading order

1. Root [README](../README.md) — orientation (5 min)
2. Chapters 00–03 — the core loop machinery
3. Chapter 04 + 05 — flagship coding agent with verification
4. Chapters 06–07 — state beyond one conversation
5. Chapters 08–09 — research & browser flagships

## Repository layout

```text
src/byoa/      the library everything teaches
chapters/      the course, chapter by chapter, executable offline
tests/         pytest suite (deterministic; no network, no keys)
examples/      fixture repo for demos
scripts/       runnable entry points (evals)
docs/          you are here
```
