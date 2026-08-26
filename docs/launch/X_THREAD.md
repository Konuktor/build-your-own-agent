# X/Twitter technical thread draft (5–8 posts)

Post 1 (hook)
Most developers use coding agents, RAG systems and MCP tools daily —
and have never seen the ~500 lines of mechanism underneath. I built a
course where you implement all of it yourself, with deterministic tests.
🧵

Post 2 (problem)
Frameworks hide the parts that break in production: how tool args get
validated, what happens when tests fail mid-run, why context strategies
silently drop instructions. You can't debug what you've never built.

Post 3 (architecture)
The repo is one path:
LLM → tools → agent loop → context → coding agent → memory+RAG →
research → browser → MCP → subagents → permissions/tracing/evals →
a capstone agent that uses everything.

Post 4 (coding agent)
The golden demo runs fully OFFLINE on a scripted model: plan → grep → read
→ edit → pytest → repair → pytest PASS → trace. Zero API keys. The loop has
real guards: tool budgets, repetition detection, wall-clock limits.

Post 5 (RAG)
RAG from scratch: BM25 (~60 lines), a hashing embedder we honestly call
lexical-only, RRF fusion, rerankers, citation firewall + abstention. The
ablation script regenerates every number so docs never go stale.

Post 6 (MCP/security/evals)
MCP client+server against the current 2026-07-28 spec (stateless core,
MRTR, mirrored HTTP headers). Permission gates, hierarchical tracing with
secret scrubbing, and a security suite where every advertised defense has
an attacking test.

Post 7 (zero-key demo)
Everything above is testable without credentials: scripted model +
fixtures + injected clocks. `pytest` = 400+ green tests. The golden demo:

python examples/golden_demo/run_demo.py

Post 8 (link)
Repo, chapter list, eval tables and the full architecture docs:
https://github.com/build-your-own-agent/build-your-own-agent If you build agents for a living, I'd genuinely like your
review of the loop guards and the RAG citation firewall.
