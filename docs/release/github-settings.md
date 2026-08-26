# GitHub settings recommendations (maintainer checklist)

Remote-only changes — nothing here is applied by automation. Recommended
values for the public launch:

## Repository

- **Description** (≤120 chars):
  `Learn AI agent engineering by building tool calling, coding agents, RAG, MCP, browser agents, evals and security from scratch.`
- **Website**: none (docs live in-repo).
- **Topics** (Settings → General):
  `ai-agents` `agentic-ai` `llm` `rag` `mcp` `coding-agent`
  `ai-engineering` `python` `agent-evaluation` `deep-research`
  `browser-agent` `tutorial` `from-scratch` `security`
- **Features**: Issues ✓ · Discussions ✓ (optional) · Wiki ✗
- **Pull requests**: require review not needed for solo start; enable
  "Automatically delete head branches".
- **Default branch**: `main`.

## Branch protection (`main`)

- Require status checks: `test / py3.12`, `test / py3.13`
  (the CI job names from `.github/workflows/ci.yml`).
- Require branches up to date.
- Do NOT allow force pushes or deletion.

## Security & analysis (Settings → Code security)

- Secret scanning: ON (+ push protection ON)
- Dependency graph: ON
- Dependabot alerts: ON (config file already at `.github/dependabot.yml`)
- CodeQL: optional; if enabled use the default Python setup with a weekly
  schedule — do not gate the deterministic CI on it.

## Releases

- Create a tag `v1.0.0` after the release checklist
  (`docs/release/CHECKLIST.md`) is fully ticked.
- Paste `docs/release/v1.0.0.md` as the release body.
- Attach the built sdist/wheel from a trusted machine (optional).

## Social preview

Upload a 1280×640 image per `docs/launch/SOCIAL_PREVIEW_SPEC.md`.
