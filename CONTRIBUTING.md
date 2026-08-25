# Contributing

Thanks for helping make this course better. The repository has one hard rule
that shapes everything else:

> **Every concept is taught by a working, tested implementation.**

## Chapter standards

A contribution to `chapters/` (new chapter or edit) must be:

1. **Runnable** — every script in the chapter executes from a fresh clone
   with no API key (`python chapters/<name>/<step>.py` exits 0).
2. **Tested** — behavior demonstrated in the chapter is covered by tests in
   `tests/` (deterministic, offline; FakeLLM + fixtures).
3. **Understandable** — mechanisms are explained step by step: what the model
   receives, what it outputs, how the host parses/executes, what can go wrong.
4. **No hidden framework magic** — if an abstraction is used, say what it
   replaces. No LangChain/CrewAI/AutoGen/LlamaIndex as core dependencies.
5. **No fake outputs** — never invent benchmark numbers, testimonials,
   screenshots, or "expected output" you have not actually produced.
6. **Minimal dependencies** — prefer the standard library; justify any addition.
7. **Cited** — technical claims link to primary references (specs, papers,
   official docs) in the chapter's context; keep citations supporting the
   implementation, not literature reviews.

## Development workflow

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

pytest          # all tests must pass
ruff check .    # lint
mypy            # type checks src/
```

CI runs all four on Python 3.12 and 3.13. A PR that fails any of them is not
reviewable.

## Adding a new tool / module

- Put reusable code in `src/byoa/<area>/` with docstrings and types
  (`disallow_untyped_defs` is enforced).
- Add focused tests under `tests/test_<area>.py`.
- If it changes what an agent can do, update the relevant chapter and, when
  warranted, `SECURITY.md`'s threat model.

## Adding a chapter

1. Open an issue describing the mechanism taught and why it belongs in scope
   (check [ROADMAP.md](ROADMAP.md) first).
2. Follow the structure of existing chapters: `README.md` +
   `step_*.py` progression + `final.py`, each runnable offline by default with
   a documented `--live` path where a real provider adds value.
3. Keep steps genuinely progressive — each step should teach exactly one idea.

## Reporting bugs & security issues

- Bugs: open an issue with reproduction steps and environment details.
- Security: see [SECURITY.md](SECURITY.md) — please do not open public issues
  for exploitable details.

## Style

- Line length 100; ruff handles formatting rules (`E,F,W,I,UP,B`).
- Comments are welcome where they teach; avoid noise comments.
- Diagrams as ASCII or Mermaid inline in markdown.
