"""Step 3 — The browser agent loop with a scripted model.

Run: python chapters/09-browser-agent/step_03_browser_agent.py
"""

from __future__ import annotations

from pathlib import Path

from byoa.browser import BrowserAgent, StaticDriver
from byoa.llm import FakeLLM

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def main() -> None:
    llm = FakeLLM(
        [
            '{"action": "click", "ref": "e1"}',   # "Sign in" link
            '{"action": "type", "ref": "e1", "text": "ada@acme.test"}',
            '{"action": "type", "ref": "e2", "text": "hunter2"}',
            '{"action": "click", "ref": "e3"}',   # submit
            '{"action": "done", "answer": "API key is ACME-4242-open"}',
        ]
    )
    agent = BrowserAgent(llm, StaticDriver(), max_steps=8)
    result = agent.run("Find my API key.", start_url=(FIXTURES / "index.html").as_uri())

    print(f"success={result.success} steps={result.steps_used}")
    print("actions taken:", [(a.kind, a.ref) for a in result.actions])
    print("final url:", result.final_url)
    print("answer:", result.answer)


if __name__ == "__main__":
    main()
