## Windows portability improvements

**Problem**: Core course scripts avoid POSIX-only APIs, but several paths
are untested on Windows: `byoa-chat` REPL input, chapter scripts using
`shlex`-style commands, and the golden demo (uses `sys.executable` quoting
that should work, but is unverified).

**Scope**: Run chapters 00–09 + golden demo on Windows; fix portability
bugs only (no new features). The rlimit sandbox stays POSIX-only by design
(documented).

**Definition of done**: all chapter scripts + golden demo exit 0 on
Windows 10/11 with Python 3.12+; CI job `windows-smoke` added for a subset.

**Files**: `chapters/**/*.py`, `examples/golden_demo/run_demo.py`,
`.github/workflows/ci.yml`.

**Testing**: the CI windows-smoke job itself is the test.
