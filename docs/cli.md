# Command-line tools

All commands work offline unless explicitly noted. Exit codes: `0` success,
`1` user/runtime error, `2` special (see `byoa-rag ask` abstention).

| Tool | Purpose | Offline? |
|---|---|---|
| `byoa-chat` | minimal chat REPL | `--scripted` yes |
| `byoa-agent` | terminal coding agent over a workspace | no (needs provider); offline demo via chapters/04 |
| `byoa-rag` | local retrieval: `ingest` / `search` / `ask` / `eval` | yes (`ask --live` uses a provider) |
| `byoa-trace` | render/summarize trace JSON exports | yes |

## byoa-chat

```bash
byoa-chat --scripted     # deterministic scripted model, no key
byoa-chat                # real provider; reads BYOA_API_KEY/BASE_URL/MODEL
```

REPL commands: `exit`, `/tokens`.

## byoa-agent

```bash
byoa-agent "add a divide function with tests" \
    --workspace examples/demo_repo \
    --allow 'pytest*' --allow 'python *'
```

Requires configured provider variables. The shell allow-list is mandatory to
configure (or defaults to pytest/python/ls). Denied commands return readable
observations to the model instead of executing.

## byoa-rag

```bash
byoa-rag ingest ./docs            # build ./.byoa-rag-index.json
byoa-rag search "rate limits" -k 3
byoa-rag ask "what is the retry policy?"           # scripted answer + citations
byoa-rag ask "..." --live                          # real provider answer
byoa-rag eval                                      # fixture metric suite
```

Exit codes: ingest/search 0/1; `ask` returns **2** when the agent correctly
abstains ("insufficient evidence") — useful for scripting.

## byoa-trace

```bash
byoa-trace show trace.json      # span tree + summary
byoa-trace summary trace.json   # counts only
```

Trace JSON is produced by `byoa.trace.Tracer.export_json()` (the capstone and
agent loop emit it; `scripts/run_capstone.py --trace-out` writes one).
