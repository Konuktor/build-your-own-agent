"""Step 1 — Plans are data: LLM output -> parsed, validated Plan object.

Run: python chapters/05-planning-verification/step_01_plan_from_llm.py

The planner prompt demands a bare JSON array. Real models wrap it in prose or
fences anyway — extract_json_array handles that; PlanParseError is the
fallback path.
"""

from __future__ import annotations

from byoa.agent.planning import PlanParseError, make_plan, parse_plan
from byoa.llm import FakeLLM


def main() -> None:
    # A realistic messy reply:
    messy = 'Sure! Here is my plan:\n```json\n["Read calc.py", "Add divide()", "Run tests"]\n```\n'
    plan = parse_plan("add division", messy)
    print("parsed plan:")
    print(plan.render())

    print("\nvia FakeLLM (make_plan):")
    llm = FakeLLM([messy])
    plan2 = make_plan(llm, "add division support")
    print(plan2.render())
    prompt_text = llm.requests[0].messages[0].content or ""
    print("prompt asked for the goal:", "add division support" in prompt_text)

    print("\nfailure path:")
    try:
        parse_plan("g", "I cannot produce JSON today.")
    except PlanParseError as exc:
        print("PlanParseError:", exc)


if __name__ == "__main__":
    main()
