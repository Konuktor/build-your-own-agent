# Chapter 10 — MCP From Scratch (2026-07-28)

**Goal:** implement the Model Context Protocol against the **current**
specification revision (`2026-07-28`) — no 2024-era assumptions.

> Implemented against: https://modelcontextprotocol.io/specification/2026-07-28/
> Key changes of this revision: stateless protocol core (no
> `initialize` handshake, no `Mcp-Session-Id`, no GET stream), request
> metadata in `_meta.io.modelcontextprotocol/*`, `server/discover`,
> Streamable HTTP mirrored headers with Base64 sentinel encoding,
> Multi Round-Trip Requests replacing server-initiated requests, cacheable
> list results. Roots/Sampling/Logging are deprecated for new work.

---

## 1. Architecture

```text
BYOA Agent
   ↓ byoa.tools.Tool (bridged)
McpClient ── transport ──▶ McpServer (subprocess | HTTP endpoint)
                              │ dispatch()
                        tools · resources · prompts
```

| Piece | File | Notes |
|---|---|---|
| JSON-RPC + `_meta` + result envelopes | `messages.py` | required meta fields; error codes incl. -32020 |
| Server core | `server.py` | stateless dispatch; MRTR; HMAC `requestState` |
| Client | `client.py` | MRTR retry loop (new id each attempt); untrusted tool defs; BYOA bridge |
| stdio binding | `stdio.py` | NDJSON framing; EOF shutdown; clients never write responses |
| Streamable HTTP | `http.py` | single `/mcp` POST endpoint; mirrored headers validated |

## 2. The stateless core

There is **no connection lifecycle**: every request is self-contained.

- Required `_meta` on every request: `protocolVersion`, `clientInfo`,
  `clientCapabilities`. Missing → `-32602`; unsupported version →
  `UnsupportedProtocolVersionError` advertising `supported`.
- `server/discover` returns identity/capabilities/versions in one shot and is
  the recommended stdio legacy probe.
- Legacy-era traffic (GET/DELETE streams, session ids) → `405` / ignored.

## 3. Multi Round-Trip Requests

Servers never open their own requests. When a tool needs user input:

```text
tools/call (id 1) ──▶ InputRequiredResult { inputRequests, requestState }
client gathers elicitation/sampling answers
tools/call (id 2) ──▶ same params + inputResponses + requestState echoed
                ◀── final ToolResult
```

`requestState` passes through the client, so it is attacker-controlled:
our server signs `{method, context, exp}` with HMAC-SHA256 and verifies
integrity + expiry + method binding on every retry. The test suite includes a
tamper attempt that must be rejected.

## 4. Streamable HTTP contract

Required headers per POST, validated against the body (`400` +
`-32020 HeaderMismatch` on any mismatch):

| Header | Source |
|---|---|
| `MCP-Protocol-Version` | `_meta.protocolVersion` |
| `Mcp-Method` | `method` |
| `Mcp-Name` | `params.name` / `params.uri` |

Values that are not header-safe use the `=?base64?...?=` sentinel (and plain
values *matching* the sentinel are force-encoded). Tool params annotated with
`x-mcp-header` mirror into `Mcp-Param-{Name}` headers; invalid annotations
make the client drop that tool from `tools/list`.

Other statuses: notifications → `202`; unknown method → `404` + `-32601`;
GET/DELETE → `405`; Origin allowlist enforced (DNS-rebinding defense).

## 5. Run the tests / E2E

```bash
pytest tests/test_mcp.py            # message layer + server + client MRTR
pytest tests/test_mcp_transports.py # stdio subprocess E2E + HTTP contract E2E
```

Both E2Es run real processes/sockets locally:
- **stdio E2E**: client spawns a server subprocess via `[python, -c, ...]`,
  discovers, calls a confirmation-gated tool through MRTR, shuts down by
  closing stdin.
- **HTTP E2E**: full header matrix (missing/mismatched version, name
  mismatch, base64 sentinel round-trip, unknown method 404, GET 405,
  session-header tolerance, Origin rejection), plus a client flow including
  MRTR over HTTP.

## 6. Security model (summary)

1. Remote servers are UNTRUSTED: descriptions, prompts, resource contents.
2. Tool annotations are untrusted unless the server is trusted.
3. `requestState`: never inspected by clients; HMAC+TTL+method-bound server-side.
4. Mirrored headers exist for intermediaries — the BODY remains source of
   truth and mismatches are hard errors.
5. Human-in-the-loop: elicitation-style confirmations map naturally onto
   Chapter 13's permission gates.

## 7. Exercises

1. Extend the stdio loop to queue unrelated notifications instead of asserting.
2. Implement `subscriptions/listen` for `tools/list_changed`.
3. Add redirect re-validation to `SafeHttpFetcher`-style guards for HTTP MCP.

## Next

Chapter 11 — subagents and handoffs.
