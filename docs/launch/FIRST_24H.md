# First 24 hours — maintainer playbook

Priority order when multiple things land at once:

1. **Install blockers** — anything preventing `pip install -e .` or the
   golden demo on a common platform. Fix forward, add a regression test,
   thank the reporter publicly.
2. **Security reports** — follow SECURITY.md privately; acknowledge within
   the stated SLA; never debate details in public issues.
3. **Broken demos / failing chapter scripts** — these contradict the core
   promise; treat as release regressions.
4. **Documentation confusion** — repeated confusion = unclear prose; fix the
   sentence, not just the reply.
5. **CI failures** — flaky test? quarantine immediately with a skip + issue,
   then root-cause; determinism is a stated guarantee.
6. **External compatibility findings** (provider/MCP interop) — verify,
   document honestly in the conformance/provider notes, add opt-in tests.
7. **Feature requests** — capture in ROADMAP/Ideas discussion; do not expand
   scope during launch week.

## canned starting points

- Install issue → ask for: OS, Python minor (`python -V`), exact commands +
  full output, whether `pytest` passes after install.
- Chapter question → point to the chapter's failure-modes table first; then
  answer specifics.
- "Why not use <framework>" → frameworks are great in production; this repo
  teaches what they abstract, and explains what they do differently.

## hygiene

- Keep `docs/MASTERY.md` gate log updated when fixes change behavior.
- Every fix ships with its regression test before the next commit.
- Close the loop: comment on the report with the PR that fixed it.
