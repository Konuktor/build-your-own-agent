#!/usr/bin/env python3
"""Compare context strategies on the fixture conversation.

Usage: python scripts/run_context_eval.py

All values are measured at runtime from deterministic fixtures. This is the
authoritative source for any numbers quoted in docs — rerun it after changing
any strategy.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from byoa.context import (  # noqa: E402
    REQUIRED_FACTS,
    FullHistory,
    ImportanceAware,
    LastN,
    MiddleOut,
    RelevanceSelection,
    TokenBudgetStrategy,
    build_fixture_conversation,
    evaluate_all,
    render_table,
)
from byoa.llm import FakeLLM  # noqa: E402

REFERENCE_BUDGET = 1200


def build_summarizing_strategy() -> TokenBudgetStrategy:
    summarizer_llm = FakeLLM(
        [
            "Summary: agent read deploy.cfg early (a deploy code was noted) and "
            "then processed many noise items."
        ]
    )
    return TokenBudgetStrategy(
        max_tokens=REFERENCE_BUDGET,
        keep_recent=6,
        summarizer=lambda msgs: summarizer_llm.complete([]).message.text(),
        name="token-budget+summary",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    # The pinned fixture models a host that marks critical facts.
    messages = build_fixture_conversation(pin_key_fact=True)
    strategies = [
        FullHistory(),
        LastN(n=6),
        MiddleOut(max_tokens=REFERENCE_BUDGET),
        TokenBudgetStrategy(max_tokens=REFERENCE_BUDGET, keep_recent=6),
        build_summarizing_strategy(),
        ImportanceAware(max_tokens=REFERENCE_BUDGET),
        RelevanceSelection(query="deploy code answer language French", k=8),
    ]
    rows = evaluate_all(strategies, messages, REQUIRED_FACTS)  # type: ignore[arg-type]

    if args.json:
        payload = [dict(vars(r), retention_ratio=r.retention_ratio) for r in rows]
        print(json.dumps(payload, indent=2))
    else:
        print(f"fixture: {len(messages)} messages; required facts: {list(REQUIRED_FACTS)}")
        print(f"reference budget: {REFERENCE_BUDGET} tokens\n")
        print(render_table(rows, budget=REFERENCE_BUDGET))
        print(
            "\nreading the table (measured above, not hardcoded):\n"
            "  full-history      keeps every fact, blows the budget (OVER)\n"
            "  last-n            fits budget, LOST the early French instruction\n"
            "  middle-out        head anchors keep French; drops old ORBIT-7\n"
            "  token-budget      evicts both sentinels under pressure\n"
            "  +summary          paraphrase drops the literal ORBIT-7 string\n"
            "  importance-pins   rescues PINNED ORBIT-7 -- but French was never"
            " pinned, so it is lost. Pins protect ONLY what they mark.\n"
            "  relevance-select  BM25 pulls back exactly the needed turns\n"
            "                    (works here because query shares vocabulary;"
            " see ch07 for its failure case)"
        )

    # The demo is honest only if losses actually occur as documented.
    by_name = {r.strategy: r for r in rows}
    assert "French" in by_name["last-n"].missing_facts
    assert by_name["full-history"].est_tokens > REFERENCE_BUDGET
    assert "ORBIT-7" in by_name["importance-pins"].facts_retained
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
