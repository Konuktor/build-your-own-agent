"""The browser agent: observe page state -> choose one action -> repeat.

Actions are JSON objects so parsing is mechanical:

    {"action": "click", "ref": "e2"}
    {"action": "type",  "ref": "e3", "text": "alice@example.com"}
    {"action": "extract"}          # ask for a fresh observation
    {"action": "done", "answer": "..."}

The agent never executes anything the driver does not expose; malformed
actions become feedback for the next step rather than crashes.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from byoa.llm import LLM, Message

from .drivers import BrowserDriver, DriverError, StaleElementError

ACTION_RISK = {
    # read-only observations
    "extract": "read_only",
    "wait": "read_only",
    # state-changing (navigation, inputs, submissions)
    "navigate": "state_changing",
    "click": "state_changing",
    "type": "state_changing",
    "back": "state_changing",
    "done": "read_only",
}
"""Risk classes consumed by permission gates (Chapter 13). Destructive actions
(e.g. submitting a delete form) are a policy decision layered on top of
'click'; drivers cannot know semantics."""

ACTION_PROMPT = """\
You are a browser agent. Goal: {goal}

Current page:
{observation}

Choose exactly ONE next action as a JSON object (no prose):
- {{"action": "click", "ref": "<element ref>"}}
- {{"action": "type", "ref": "<element ref>", "text": "<text>"}}
- {{"action": "navigate", "url": "<url>"}}
- {{"action": "extract", "ref": "<optional element ref>"}}
- {{"action": "back"}}
- {{"action": "done", "answer": "<final answer>"}}

Prefer clicking links/buttons by their visible label. Reply with ONLY the JSON.
"""


@dataclass(frozen=True)
class BrowserAction:
    kind: str
    ref: str | None = None
    text: str | None = None
    url: str | None = None

    @property
    def risk(self) -> str:
        return ACTION_RISK.get(self.kind, "unknown")


class ActionParseError(Exception):
    pass


def parse_action(raw: str) -> BrowserAction:
    """Parse a model reply into an action; raise on garbage."""
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        raise ActionParseError("no JSON object found in model reply")
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        raise ActionParseError(f"invalid JSON: {exc}") from exc
    if not isinstance(data, dict) or "action" not in data:
        raise ActionParseError("missing 'action' key")
    kind = str(data["action"]).lower()
    if kind not in {"click", "type", "done", "navigate", "extract", "back"}:
        raise ActionParseError(f"unsupported action {kind!r}")
    raw_text = data.get("text")
    if raw_text is None and kind == "done":
        raw_text = data.get("answer")
    return BrowserAction(
        kind=kind,
        ref=data.get("ref"),
        text=str(raw_text) if raw_text is not None else None,
        url=data.get("url"),
    )


@dataclass
class BrowserRunResult:
    answer: str
    steps_used: int
    success: bool
    final_url: str
    actions: list[BrowserAction] = field(default_factory=list)


@dataclass
class _StepRecord:
    observation: str
    raw_reply: str
    action: BrowserAction | None = None
    outcome: str = ""


class BrowserAgent:
    def __init__(self, llm: LLM, driver: BrowserDriver, *, max_steps: int = 10) -> None:
        self.llm = llm
        self.driver = driver
        self.max_steps = max_steps

    def run(self, goal: str, start_url: str) -> BrowserRunResult:
        state = self.driver.open(start_url)
        records: list[_StepRecord] = []
        actions: list[BrowserAction] = []

        for step in range(1, self.max_steps + 1):
            observation = state.render_for_model()
            prompt = ACTION_PROMPT.format(goal=goal, observation=observation)
            reply = self.llm.complete([Message(role="user", content=prompt)]).message.text()

            try:
                action = parse_action(reply)
            except ActionParseError as exc:
                record = _StepRecord(observation, reply, outcome=f"parse error: {exc}")
                records.append(record)
                continue

            if action.kind == "done":
                records.append(_StepRecord(observation=observation, raw_reply=reply, action=action))
                return BrowserRunResult(
                    answer=action.text or "",
                    steps_used=step,
                    success=True,
                    final_url=self.driver.current_url,
                    actions=actions,
                )

            outcome = self._execute(action, expected_epoch=state.epoch)
            records.append(_StepRecord(observation, reply, action=action, outcome=outcome))
            actions.append(action)
            state = self.driver.state()

        return BrowserRunResult(
            answer="(max steps reached without done)",
            steps_used=self.max_steps,
            success=False,
            final_url=self.driver.current_url,
            actions=actions,
        )

    def _execute(self, action: BrowserAction, *, expected_epoch: int | None = None) -> str:
        driver = self.driver
        try:
            if action.kind == "click":
                if not action.ref:
                    return "ERROR: click requires a ref"
                return driver.click(action.ref, expected_epoch=expected_epoch)
            if action.kind == "type":
                if not action.ref or action.text is None:
                    return "ERROR: type requires ref and text"
                return driver.type_text(
                    action.ref, action.text, expected_epoch=expected_epoch
                )
            if action.kind == "navigate":
                if not action.url:
                    return "ERROR: navigate requires url"
                state = driver.open(action.url)
                return f"navigated to {state.url}"
            if action.kind == "extract":
                text = driver.extract_text(action.ref, expected_epoch=expected_epoch)
                return f"EXTRACTED: {text[:600]}"
            if action.kind == "back":
                state = driver.back()
                return f"went back to {state.url}"
            return f"ERROR: unknown action {action.kind}"
        except StaleElementError as exc:
            return f"ERROR: stale observation - {exc}"
        except DriverError as exc:
            return f"ERROR: {exc}"
        except Exception as exc:  # noqa: BLE001 - driver errors are observations
            return f"ERROR: {type(exc).__name__}: {exc}"

    def debug_steps(self) -> list[dict[str, Any]]:
        return [vars(record) for record in getattr(self, "_last_records", [])]
