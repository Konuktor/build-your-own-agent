## External MCP interoperability check

**Problem**: BYOA's MCP client/server is verified against itself. Official
MCP SDKs exist in other ecosystems; cross-implementation behavior is
explicitly marked untested in docs/protocols/mcp-2026-07-28.md.

**Scope**: Add an opt-in integration module that (a) launches a small
third-party MCP server implementation against the BYOA client over stdio,
and/or (b) connects an official SDK client to the BYOA server. Pin external
deps in a dedicated extras group; never run in default CI.

**Definition of done**: opt-in pytest module (skipped without the extra),
documented results appended to docs/protocols/mcp-2026-07-28.md
("Interoperability status"), any protocol gaps filed as separate issues.

**Files**: new `tests/mcp_interop/`, `pyproject.toml` extras.
