# Agent Security Architecture

Threat boundaries and the mechanical defenses implemented for each. Every row
cites the tests that attack it — if a defense changes, its test must too.

## Threat model & defenses

| # | Threat | Defense (mechanical) | Tests |
|---|--------|----------------------|-------|
| 1 | Path traversal (`..`, absolute) | resolve + containment check | `tests/security/test_adversarial.py::TestPathAttacks` |
| 2 | Symlink escape (file or dir) | post-resolution containment | same |
| 3 | Secret file reads (`.env*`) | protected-name patterns incl. globs; enforced in resolve AND content tools | `test_env_read_via_every_tool_denied` |
| 4 | Shell command chaining / injection | metacharacter rejection outside quotes; allow-list on top | `TestShellInjectionAndSecrets` |
| 5 | Secret leakage to subprocesses | sanitized child env (PATH/HOME/locale only) | `test_shell_child_env_sanitized_against_leak` |
| 6 | Secrets in traces | key-pattern scrubbing in span attributes | `test_trace_never_records_secret_values` |
| 7 | Excessive agency (cost/runaway) | max_tool_calls, wall clock, error budget, repetition detector | `TestExcessiveAgency`, runtime guard tests |
| 8 | Tool-description poisoning | descriptions are model-facing data only; host still validates args + policy; registry refuses unknown calls | `TestToolDescriptionPoisoning` |
| 9 | Retrieved-document injection (RAG) | evidence wrapped `<untrusted_evidence>`; citation firewall; uncited factual sentences dropped; abstention | `tests/test_rag_deep.py::TestInjectionResistance`, evals/security |
|10 | Memory poisoning | recalled memory is labeled tool data; never enters system slot (`compose_system_prompt`) | `tests/test_memory_deep.py::TestInjectionContainment` |
|11 | Malicious MCP server: requestState tamper/replay | HMAC integrity + expiry + method binding server-side | `tests/security/test_mcp_and_retrieval.py::TestRequestStateSecurity` |
|12 | MCP header spoofing (intermediary routing) | mirrored headers validated vs body → `-32020` | `tests/test_mcp_transports.py` |
|13 | SSRF via research fetching | scheme allow-list + DNS-resolved private/loopback/link-local rejection | `TestSSRF` |
|14 | Untrusted remote tools executing | permission gate consulted before bridged tools run; denials are observations | `TestPoisonedRemoteTool` |
|15 | Browser side effects without consent | ACTION_RISK classes feed Chapter 13 gates; extract/wait are read-only | browser deep tests + permissions |

## Honest limitations

- **Allow-list ≠ sandbox.** Quoted interpreter code inside an allowed pattern
  is arbitrary code within that scope; real isolation needs OS/container
  sandboxes (Section 17 documents our baseline).
- fnmatch patterns match literal strings; exotic shell quoting beyond the
  metachar guard is out of scope for teaching code.
- DNS rebinding and HTTP redirects require per-request re-validation in
  production; `SafeHttpFetcher` validates pre-connect only.
- Prompt injection cannot be *fully solved* by any single layer; the strategy
  here is defense-in-depth plus making every boundary observable and tested.
- MCP authorization (OAuth 2.1) is documented as a spec concern but not
  implemented — no network/OAuth in this repository by design.
