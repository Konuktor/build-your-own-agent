#!/usr/bin/env python3
"""Live provider compatibility smoke (opt-in; never runs in CI).

Checks, against whatever OpenAI-compatible endpoint BYOA_* points at:

  1. basic completion
  2. multi-turn context retention
  3. tool call issued + tool result accepted
  4. streaming text deltas
  5. usage metadata (reported when the provider sends it)
  6. timeout/error mapping (invalid key path is NOT tested to avoid lockouts)

Usage:
    export BYOA_API_KEY=... BYOA_BASE_URL=https://api.openai.com/v1 BYOA_MODEL=gpt-4o-mini
    python scripts/provider_smoke.py

Without configuration it prints SKIPPED and exits 0. Makes a handful of tiny
calls only.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from byoa.config import load_settings                       # noqa: E402
from byoa.llm import Message, OpenAICompatLLM               # noqa: E402
from byoa.tools import ToolRegistry, make_tool              # noqa: E402


def skipped(reason: str) -> int:
    print(f"SKIPPED: live provider not configured ({reason})")
    return 0


def main() -> int:
    try:
        settings = load_settings()
    except Exception as exc:
        return skipped(f"{exc}")
    if settings.api_key in ("", "unset", "replace-me"):
        return skipped("BYOA_API_KEY not set")

    llm = OpenAICompatLLM(settings, timeout_s=60)
    results: list[tuple[str, bool, str]] = []

    def check(name: str, fn) -> None:  # type: ignore[no-untyped-def]
        try:
            detail = fn()
            results.append((name, True, str(detail)))
        except Exception as exc:  # noqa: BLE001
            results.append((name, False, f"{type(exc).__name__}: {exc}"))

    def basic() -> str:
        r = llm.complete([Message(role="user", content="Reply with exactly: OK")])
        assert "OK" in r.message.text().upper()
        return f"finish={r.finish_reason}"

    def multi_turn() -> str:
        msgs = [
            Message(role="user", content="My favorite number is 17."),
            Message(role="assistant", content="Noted."),
            Message(role="user", content="What is my favorite number? Reply with just it."),
        ]
        out = llm.complete(msgs).message.text()
        assert "17" in out
        return "context retained"

    registry = ToolRegistry()
    registry.register(make_tool(
        "get_weather", "weather lookup",
        {"type": "object",
         "properties": {"city": {"type": "string"}},
         "required": ["city"]},
        lambda a: "sunny",
    ))

    def tool_call() -> str:
        msgs = [Message(role="user",
                        content="Use the get_weather tool for Tokyo, then answer.")]
        r = llm.complete(msgs, tools=registry.schemas())
        if not r.message.tool_calls:
            return "provider chose not to call tools (ok)"
        call = r.message.tool_calls[0]
        observation = registry.execute(call.name, call.arguments)
        msgs += [r.message,
                 Message(role="tool", content=observation, tool_call_id=call.id)]
        final = llm.complete(msgs, tools=registry.schemas())
        assert final.message.text()
        return f"called {call.name}"

    def streaming() -> str:
        chunks = list(llm.stream(
            [Message(role="user", content="Count from one to three, words only.")]))
        assert chunks and any(c.strip() for c in chunks)
        return f"{len(chunks)} chunks"

    check("basic completion", basic)
    check("multi-turn", multi_turn)
    check("tool call roundtrip", tool_call)
    check("streaming", streaming)

    print(f"provider smoke vs {settings.base_url} model={settings.model}")
    failures = 0
    for name, ok_flag, detail in results:
        mark = "PASS" if ok_flag else "FAIL"
        print(f"  [{mark}] {name}: {detail[:90]}")
        failures += 0 if ok_flag else 1

    # usage metadata is informational
    try:
        info = llm.complete([Message(role="user", content="hi")])
        u = info.usage
        print(f"  [info] usage reported: in={getattr(u,'input_tokens','?')} "
              f"out={getattr(u,'output_tokens','?')}" if u else "  [info] no usage sent")
    except Exception:  # noqa: BLE001 - informational only
        pass

    print("note: timeout/error mapping is covered by offline tests "
          "(tests/test_llm_errors.py)")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
