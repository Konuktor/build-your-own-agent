# v1.0.0 release checklist

All local items verified during the release-hardening pass unless noted.
Remote/GitHub-side items stay unchecked until the maintainer performs them.

## Code

- [x] `ruff check .` — clean
- [x] `mypy` — clean (76 source files)
- [x] `pytest` — 435 passed (Linux/py3.13)
- [x] no TODO/FIXME/dummy leftovers (final audit; Protocol bases + fixture
      strings reviewed manually)

## Evals

- [x] `scripts/run_evals.py` — 100% (5 tasks)
- [x] suites: tool-use/retrieval/security — 100% (8 tasks)
- [x] `scripts/run_coding_evals.py` — 100% (3 fixture projects)
- [x] `scripts/run_context_eval.py` — deterministic table regenerated
- [x] `scripts/run_rag_eval.py` — v1 smoke + v2 dataset tables regenerated
- [ ] rerun all evals after any post-checklist change

## Docs

- [x] README hero rebuilt; quickstart commands executed verbatim
- [x] golden demo output in README matches generated EXPECTED_OUTPUT.txt
- [x] docs/cli.md documents every console script
- [x] architecture pages: runtime/context/rag/evals/security/subagents/mcp
- [x] MCP conformance statement (`docs/protocols/mcp-2026-07-28.md`)
- [x] red-team log (`docs/security/red-team-v1.md`)
- [x] CHANGELOG reflects user-visible work

## Security

- [x] red-team pass executed (`docs/security/red-team-v1.md`)
- [x] every advertised defense has an attacking test
- [x] secret scan clean (`git grep` patterns)
- [x] `.env.example` present; no real secrets tracked

## Package

- [x] `python -m build` from clean dist
- [x] wheel contents inspected (no fixtures/tests/junk inside wheel)
- [x] wheel install into fresh venv; CLI `--help` + golden demo ran
- [x] version metadata consistent (pyproject = package = 1.0.0)

## Portability

- [x] Linux (this machine): full pass
- [ ] macOS: not exercised here — CI matrix covers build/tests on py3.12/3.13;
      POSIX-only sandbox rlimits are documented
- [ ] Windows: not exercised; base course scripts avoid POSIX-only APIs but
      sandbox rlimits and shell examples assume a POSIX shell

## E2E

- [x] golden demo · coding agent · RAG · research · browser static ·
      browser Playwright · MCP stdio · MCP HTTP · subagents · security ·
      capstone

## Remote / maintainer-only (unchecked by design)

- [ ] push branch / open PR / merge after review
- [ ] GitHub settings per docs/release/github-settings.md (description,
      topics, branch protection, code-security features)
- [ ] upload social preview image (spec: docs/launch/SOCIAL_PREVIEW_SPEC.md)
- [ ] tag `v1.0.0` + GitHub Release with docs/release/v1.0.0.md body
- [ ] publish announcement threads/posts (optional)
