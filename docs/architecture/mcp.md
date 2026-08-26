# MCP Architecture (2026-07-28)

Implementation: `src/byoa/mcp/` · Chapter: `chapters/10-mcp/`
Spec: <https://modelcontextprotocol.io/specification/2026-07-28/>

## Layering

```text
┌──────────────────────────────────────────────┐
│ BYOA Agent / byoa.tools.Tool bridge          │
├──────────────────────────────────────────────┤
│ McpClient: MRTR retry loop, untrusted-def    │
│ filtering, header building                   │
├──────────────────────────────────────────────┤
│ transports: StdioClientTransport |           │
│             HttpTransport                    │
├──────────────────────────────────────────────┤
│ JSON-RPC messages + _meta (messages.py)      │
├──────────────────────────────────────────────┤
│ McpServer.dispatch (server.py)               │
│  tools/call → registry + MRTR NeedInput      │
│  resources/read, prompts/get                 │
│  server/discover                             │
└──────────────────────────────────────────────┘
```

## Protocol-era decisions encoded

| Era question | Our behavior |
|---|---|
| Handshake? | none; per-request `_meta` required |
| Sessions? | none; `Mcp-Session-Id` ignored |
| GET stream? | absent; GET returns 405 |
| Server→client requests? | never; MRTR `InputRequiredResult` only |
| Version mismatch? | `-32005` w/ `supported` list (400 on HTTP) |
| Header/body mismatch? | `400` + `-32020 HeaderMismatch` |

## requestState integrity pipeline

```text
sign:   body = json({method, context, exp}); state = hex(body) + "." + HMAC(body)
verify: split, constant-time compare, method binding, expiry check
```

Tampering with any byte fails verification (`tests/test_mcp.py` includes a
path-swap forgery attempt).

## Trust boundaries

1. **Remote server identity** is self-reported (`serverInfo`) — display only.
2. **Tool descriptions/annotations** are data for the model, never host
   instructions; invalid `x-mcp-header` schemas drop the tool client-side.
3. **Resource/prompt contents** are untrusted input to the LLM context —
   same boundary as Chapter 07's retrieved documents.
4. **requestState** integrity protects against cross-user replay within the
   TTL window; single-use invariants need server-side storage (documented).

## What we deliberately did not implement

Subscriptions (`subscriptions/listen`), pagination cursors beyond pass-through,
completion API, OAuth 2.1 authorization (documented pointer), and the Tasks
extension. Each is additive; the core here matches the current revision's
normative surface that a minimal conforming client/server needs.
