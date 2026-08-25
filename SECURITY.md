# Security Policy

Agent repositories deserve more security scrutiny than average: this code
demonstrates giving language models access to your filesystem and shell.

## Supported versions

| Version | Supported |
|---|---|
| 0.1.x | ✅ |

## Reporting a vulnerability

Open a private security advisory via GitHub ("Report a vulnerability") or
contact the maintainers directly. Please do not open public issues for
exploitable details. We aim to acknowledge reports within 7 days.

## Threat model (what this repo defends against)

The code teaches agents that can read/write files and run commands. Baseline
protections implemented in v0.1:

### Filesystem tools (`byoa.tools.fs`)

- **Workspace containment** — every model-provided path is resolved and must
  remain inside the workspace root; absolute paths, `..` traversal, and
  symlink escapes are refused.
- **Protected files** — `.env` (configurable) is denied even inside the
  workspace so secrets are not read into model context by default.
- **Bounded reads** — file reads are capped; oversized content is head+tail
  truncated with explicit markers.

### Shell tool (`byoa.tools.shell`)

- **Allow-list only** — commands run only if they match human-configured
  fnmatch patterns; denials return readable observations instead of executing.
- **Sanitized child environment** — child processes receive a minimal env
  (`PATH`, `HOME`, locale vars); `BYOA_API_KEY` and other secrets do not leak
  into commands or their output.
- **Hard timeout** — commands are killed after the policy timeout; per-call
  requests cannot exceed the policy cap.
- **Output caps** — stdout/stderr are truncated before entering context.

### Agent loop

- **max_turns** bounds cost and runaway behavior.
- **Error containment** — tool exceptions become observations; the loop never
  crashes because a tool did.
- **Traces** — every request/tool call/result is recorded for audit.

### Research pipeline (`byoa.research`)

- Quotes must occur verbatim in fetched sources; fabricated quotes are dropped.
- Reports render only from validated claims; unknown `[S#]` citations are stripped.
- Insufficient evidence produces an explicit insufficient-evidence report.

### Browser agent (`byoa.browser`)

- Tests use local fixture pages only; no live-web dependencies.
- StaticDriver fetches over file:// and http(s) with size/time limits;
  Playwright runs headless locally when explicitly installed.

## Known limitations (documented, not hidden)

- The allow-list matches raw command strings; sophisticated evasion of
  fnmatch patterns is out of scope for teaching code. Use containers for
  real isolation (roadmap).
- `PersistentMemory` rewrites one JSON file; no concurrent-writer safety.
- `StaticDriver` submits forms as GET; credentials typed into fixture forms
  appear in URLs by design — never point these demos at real sites.
- Prompt injection defenses for retrieved/web content are planned (ROADMAP
  v0.3); treat fetched content as untrusted today.

## Guidance for users

- Run examples against throwaway directories (`examples/demo_repo` copies).
- Configure the narrowest allow-list that works; start from `pytest*`,
  `python *`.
- Never commit real `.env` files; `.env.example` documents required vars.
