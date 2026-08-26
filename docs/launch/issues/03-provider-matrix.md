## Local provider verification matrix (Ollama / llama.cpp / vLLM)

**Problem**: scripts/provider_smoke.py exists but only OpenAI's hosted shape
is documented. Local servers vary in tool-call streaming details.

**Scope**: Verify provider_smoke against Ollama (`/v1`), llama.cpp server,
and vLLM; record per-check results into a small matrix doc; add
provider-specific quirks to docs/cli.md or a new providers page.

**Definition of done**: matrix committed under docs/providers.md with honest
pass/fail per capability per server version tested.

**Files**: `scripts/provider_smoke.py`, new `docs/providers.md`.
