"""Chapter 09 final — the full login flow, engine of your choice.

Run:
    python chapters/09-browser-agent/final.py                    # StaticDriver
    python chapters/09-browser-agent/final.py --engine playwright  # real Chromium

Both engines speak the same BrowserDriver protocol; the agent cannot tell
the difference. That substitution seam is the architecture lesson.
"""

from __future__ import annotations

import argparse
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine", choices=["static", "playwright"], default="static")
    args = parser.parse_args()

    from byoa.browser import BrowserAgent
    from byoa.llm import FakeLLM

    script = [
        '{"action": "click", "ref": "e1"}',
        '{"action": "type", "ref": "e1", "text": "ada@acme.test"}',
        '{"action": "type", "ref": "e2", "text": "hunter2"}',
        '{"action": "click", "ref": "e3"}',
        '{"action": "done", "answer": "API key is ACME-4242-open"}',
    ]
    llm = FakeLLM(script)  # type: ignore[arg-type]

    if args.engine == "playwright":
        from byoa.browser.playwright_driver import PlaywrightDriver

        context = PlaywrightDriver(headless=True)
    else:
        from byoa.browser import StaticDriver

        context = StaticDriver()

    # PlaywrightDriver supports context-manager lifecycle; StaticDriver is
    # usable directly.
    if hasattr(context, "__enter__"):
        with context as driver:
            _run(agent_for(llm, driver))
    else:
        driver = context
        _run(agent_for(llm, driver))


def agent_for(llm: object, driver: object) -> BrowserAgent:
    from byoa.browser import BrowserAgent

    return BrowserAgent(llm, driver, max_steps=8)  # type: ignore[arg-type]


def _run(agent: BrowserAgent) -> None:
    result = agent.run("Find my API key.", start_url=(FIXTURES / "index.html").as_uri())
    print(f"engine run: success={result.success} steps={result.steps_used}")
    print("actions:", [(a.kind, a.ref) for a in result.actions])
    print("final url:", result.final_url)
    print("answer:", result.answer)


if __name__ == "__main__":
    main()
