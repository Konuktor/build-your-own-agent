# References

Primary sources behind mechanisms taught in this repository. Prefer these
over secondary blog posts when checking a claim.

## Language modeling basics

- Attention Is All You Need — Vaswani et al., 2017. Transformer architecture.
  https://arxiv.org/abs/1706.03762
- OpenAI API reference (chat completions shape, tool calling fields).
  https://platform.openai.com/docs/api-reference/chat

## Tool calling & agents

- ReAct: Synergizing Reasoning and Acting in Language Models — Yao et al.,
  2022 (ICLR 2023). The observe→reason→act pattern this course implements.
  https://arxiv.org/abs/2210.03629
- Toolformer: Language Models Can Teach Themselves to Use Tools — Schick
  et al., 2023. https://arxiv.org/abs/2302.04761
- Model Context Protocol specification — Anthropic (planned chapter).
  https://modelcontextprotocol.io

## Retrieval

- BM25 — Robertson & Zaragoza, "The Probabilistic Relevance Framework: BM25
  and Beyond", Foundations and Trends in IR, 2009.
- Dense Passage Retrieval for Open-Domain Question Answering — Karpukhin et
  al., 2020. https://arxiv.org/abs/2004.04906
- Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks — Lewis
  et al., 2020. https://arxiv.org/abs/2005.11401

## Evaluation

- SWE-bench: Can Language Models Resolve Real-World GitHub Issues? — Jimenez
  et al., 2023. https://arxiv.org/abs/2310.06770
- AgentBench: Evaluating LLMs as Agents — Liu et al., 2023.
  https://arxiv.org/abs/2308.03688

## Browser automation

- Playwright documentation — Microsoft.
  https://playwright.dev/python/docs/intro
- WebArena: A Realistic Web Environment for Building Autonomous Agents —
  Zhou et al., 2023. https://arxiv.org/abs/2307.13854

## Safety & security

- Prompt Injection attacks against LLM-integrated applications — Greshake et
  al., 2023. https://arxiv.org/abs/2302.12173
- OWASP Top 10 for LLM Applications. https://owasp.org/www-project-top-10-for-large-language-model-applications/

> Citation policy: chapters link primary material where a specific design
> follows prior art. The implementations here are original educational code,
> written independently for teaching clarity.
