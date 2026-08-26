# v1.0.0 Release Baseline (verified)

- Commit: `abd5b57` ("final verification recorded; mastery pass complete")
- Working tree: clean; `git diff --check` clean
- ruff: All checks passed
- mypy: Success, no issues in 76 source files
- pytest: 435 passed (Linux, Python 3.13, Playwright Chromium installed)
- build: sdist + wheel OK
- evals: tool-use suite 100% (5 tasks); RAG ablation regenerates OK;
  capstone E2E OK

All numbers above were re-executed at the start of the release-hardening
pass, not copied from prior reports.
