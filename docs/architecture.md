# Architecture

## Layering

```text
┌────────────────────────────────────────────────────────────┐
│ chapters / examples / CLIs   (teaching surface)            │
├────────────────────────────────────────────────────────────┤
│ agents: CodingAgent · VerifiedAgent · DeepResearchAgent ·  │
│         BrowserAgent        (assembly + policy)            │
├──────────────┬───────────────┬─────────────────────────────┤
│ agent loop   │ context       │ evals                        │
│ (AgentLoop,  │ (Context-     │ (TaskSpec → metrics on      │
│  Trace)      │  Manager)     │  FakeLLM runs)               │
├──────────────┴───────────────┴─────────────────────────────┤
│ tools: ToolRegistry · Workspace FS · ShellPolicy · todos    │
│ memory: WorkingMemory · PersistentMemory · Instructions     │
│ retrieval: chunking · BM25 · embeddings · retrieval eval    │
│ browser: dom parser · StaticDriver · PlaywrightDriver       │
│ research: Source/Evidence/Claim · pipeline                  │
├────────────────────────────────────────────────────────────┤
│ llm: Message/ToolCall types · LLM protocol                 │
│      FakeLLM (scripted) · OpenAICompatLLM (stdlib HTTP)    │
├────────────────────────────────────────────────────────────┤
│ config: BYOA_API_KEY / BYOA_BASE_URL / BYOA_MODEL          │
└────────────────────────────────────────────────────────────┘
```

Dependency rule: arrows point downward only. Agents depend on the loop and
tools; the loop depends only on `llm` + `tools` interfaces; nothing above
`llm` knows which provider is configured.

## The request lifecycle of one agent turn

```text
AgentLoop.run(task)
  messages = [system] + history + [user(task)]
  view = ContextManager.fit(messages)          # if budget set
  resp = LLM.complete(view, tools=registry.schemas())
  ├─ no tool_calls → return AgentResult(output, "completed")
  └─ for each ToolCall:
       observation = registry.execute(name, args)   # validates; never raises
       trace.add(tool_call/tool_result)
       messages.append(Message(role="tool", ...))
  (repeat until answer or max_turns)
```

## Key invariants

1. **The registry is a total boundary.** `execute()` returns a string for
   every input: results, validation errors, tool exceptions.
2. **History is canonical; the view is disposable.** Compaction never mutates
   stored conversation.
3. **Provenance before prose.** Research reports render from validated claims;
   quotes must exist verbatim in sources.
4. **Engines are substitutable.** StaticDriver and PlaywrightDriver satisfy
   one protocol; the browser agent is engine-agnostic (tests prove it).
5. **Determinism by default.** FakeLLM + fixtures make every test/demo
   reproducible; live providers are opt-in.

## Testing strategy

| Layer | Approach |
|---|---|
| LLM | scripted FakeLLM; local HTTP server for wire-format tests |
| Tools | tmp_path workspaces; traversal/denylist cases |
| Loop | scripted multi-turn scenarios incl. failure modes |
| Retrieval | labeled fixtures with known success AND failure cases |
| Research | fabricated quotes/citations asserted dropped |
| Browser | local HTML fixtures; Playwright suite skips cleanly |
| Evals | end-to-end tasks asserting final workspace state |
