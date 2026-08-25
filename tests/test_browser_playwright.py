"""Optional Playwright integration tests.

These run only when the ``browser`` extra and Chromium are installed:

    pip install -e ".[browser]"
    playwright install chromium

Everything uses local file:// fixtures; no public websites are touched.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from byoa.browser.agent import BrowserAgent
from byoa.browser.playwright_driver import PlaywrightDriver

pytest.importorskip("playwright", reason="playwright extra not installed")


def _chromium_available() -> bool:
    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as pw:
            return bool(pw.chromium.executable_path) and Path(pw.chromium.executable_path).exists()
    except Exception:  # noqa: BLE001
        return False


@pytest.fixture(scope="module")
def driver() -> PlaywrightDriver:
    if not _chromium_available():
        pytest.skip("Chromium not installed (run: playwright install chromium)")
    with PlaywrightDriver() as d:
        yield d


def site(name: str) -> str:
    return (Path(__file__).parent / "fixtures" / "site" / name).resolve().as_uri()


def test_playwright_observation_matches_static_shape(driver: PlaywrightDriver) -> None:
    state = driver.open(site("index.html"))
    assert "Acme Portal" in state.title
    kinds = [el.kind for el in state.elements]
    assert "link" in kinds
    refs = [el.ref for el in state.elements]
    assert refs == sorted(refs, key=lambda r: int(r[1:]))


def test_playwright_login_flow(driver: PlaywrightDriver) -> None:
    driver.open(site("login.html"))
    refs = {el.attributes.get("name"): el.ref for el in driver.state().elements}
    assert "typed into username" in driver.type_text(refs["username"], "bob")
    outcome = driver.click(next(el.ref for el in driver.state().elements if el.is_submit))
    assert "now at" in outcome
    assert "dashboard.html" in driver.current_url


def test_browser_agent_runs_on_real_chromium(driver: PlaywrightDriver) -> None:
    from byoa.llm import FakeLLM

    script = [
        '{"action": "click", "ref": "e1"}',
        '{"action": "type", "ref": "e1", "text": "carol"}',
        '{"action": "click", "ref": "e3"}',
        '{"action": "done", "answer": "reached dashboard"}',
    ]
    agent = BrowserAgent(FakeLLM(script), driver, max_steps=6)
    result = agent.run("Sign in", start_url=site("index.html"))
    assert result.success
    assert "dashboard.html" in result.final_url
