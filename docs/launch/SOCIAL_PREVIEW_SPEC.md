# Social preview image spec (1280×640)

One flat background, three text layers, no logos, no screenshots, no metrics.

```text
┌──────────────────────────────────────────────────────────────┐
│  background: #0D1117 (GitHub dark canvas)                    │
│                                                              │
│  BUILD YOUR OWN AGENT            ← 96px bold, #F0F6FC        │
│                                  ← monospace accent ok       │
│  LLM → TOOLS → AGENT LOOP → RAG  ← 36px, #58A6FF             │
│  → MCP → BROWSER → EVALS         ← same line style           │
│                                                              │
│  From first principles. No framework magic.                  │
│  Deterministic tests. Runs offline.   ← 28px, #8B949E        │
│                                                              │
│  [small bottom-left] python • zero runtime deps              │
└──────────────────────────────────────────────────────────────┘
```

Rules: max three colors (#0D1117 / #F0F6FC / #58A6FF + one gray),
no emoji, no stock robot art, generous margins (≥64px). The maintainer can
produce it with any design tool or a 20-line HTML/CSS screenshot.
