from __future__ import annotations

from pathlib import Path

import pytest

from byoa.browser import (
    ActionParseError,
    BrowserAgent,
    DriverError,
    PageState,
    StaticDriver,
    parse_action,
    parse_page,
)

SITE_DIR = Path(__file__).parent / "fixtures" / "site"


def url(name: str) -> str:
    return (SITE_DIR / name).as_uri()


INDEX = """<html><head><title>Test Page</title></head><body>
<p>Hello world</p>
<a href="next.html">Go next</a>
<form action="submit.html" method="get">
<input type="text" name="q" aria-label="Query">
<input type="submit" value="Search">
</form>
</body></html>"""


class TestDomParsing:
    def test_elements_get_stable_refs_in_order(self) -> None:
        state = parse_page(INDEX, "fixture://index")
        assert [el.ref for el in state.elements] == ["e1", "e2", "e3"]
        assert state.elements[0].kind == "link"
        assert state.elements[1].kind == "textbox"
        assert state.elements[2].kind == "button"

    def test_title_and_text_extracted(self) -> None:
        state = parse_page(INDEX, "fixture://index")
        assert state.title == "Test Page"
        assert "Hello world" in state.text

    def test_render_for_model_lists_refs(self) -> None:
        state = parse_page(INDEX, "fixture://index")
        rendered = state.render_for_model()
        assert "[e1] link: 'Go next'" in rendered
        assert "[e2]" in rendered and "[e3]" in rendered

    def test_script_content_is_ignored(self) -> None:
        html = (
            "<html><head><title>T</title></head><body>"
            "<script>var x=1;</script><p>ok</p></body></html>"
        )
        state = parse_page(html, "fixture://s")
        assert "var x" not in state.text

    def test_empty_page_is_safe(self) -> None:
        state: PageState = parse_page("<html></html>", "fixture://empty")
        assert state.elements == [] and state.title == ""


class TestStaticDriver:
    def test_open_file_url(self) -> None:
        driver = StaticDriver()
        state = driver.open(url("index.html"))
        assert "Acme Portal" in state.title
        assert driver.current_url.startswith("file://")

    def test_click_link_navigates(self) -> None:
        driver = StaticDriver()
        driver.open(url("index.html"))
        outcome = driver.click("e1")  # Sign in link
        assert "navigated" in outcome
        assert "Sign in" in driver.state().title

    def test_type_then_submit_carries_values_in_url(self) -> None:
        driver = StaticDriver()
        driver.open(url("login.html"))
        refs = {el.attributes.get("name"): el.ref for el in driver.state().elements}
        driver.type_text(refs["username"], "alice")
        driver.type_text(refs["password"], "wonderland")
        outcome = driver.click(_submit_ref(driver))
        assert "submitted" in outcome
        assert "username=alice" in driver.current_url
        assert "password=wonderland" in driver.current_url
        # navigation actually happened
        assert "Dashboard" in driver.state().title

    def test_unknown_ref_raises(self) -> None:
        driver = StaticDriver()
        driver.open(url("index.html"))
        with pytest.raises(DriverError, match="unknown element ref"):
            driver.click("e999")

    def test_type_into_non_input_reports_error(self) -> None:
        driver = StaticDriver()
        driver.open(url("index.html"))
        link_ref = next(el.ref for el in driver.state().elements if el.kind == "link")
        result = driver.type_text(link_ref, "x")
        assert result.startswith("ERROR:")


def _submit_ref(driver: StaticDriver) -> str:
    return next(el.ref for el in driver.state().elements if el.is_submit)


class TestActionParsing:
    def test_valid_actions(self) -> None:
        assert parse_action('{"action": "click", "ref": "e2"}').ref == "e2"
        typed = parse_action('{"action": "type", "ref": "e3", "text": "hi"}')
        assert (typed.kind, typed.ref, typed.text) == ("type", "e3", "hi")
        done = parse_action('Done! {"action": "done", "answer": "ACME-4242"}')
        assert done.kind == "done" and done.text == "ACME-4242"

    def test_garbage_rejected(self) -> None:
        for bad in ["no json here", "[1,2]", '{"nope": 1}', '{"action": "fly"}']:
            with pytest.raises(ActionParseError):
                parse_action(bad)


class TestBrowserAgentEndToEnd:
    SCRIPT = [
        '{"action": "click", "ref": "e1"}',  # index -> login ("Sign in" is e1)
        '{"action": "type", "ref": "e1", "text": "alice@example.com"}',
        '{"action": "type", "ref": "e2", "text": "hunter2"}',
        '{"action": "click", "ref": "e3"}',  # submit
        '{"action": "done", "answer": "API key: ACME-4242-open"}',
    ]

    def test_login_flow_with_scripted_model(self) -> None:
        from byoa.llm import FakeLLM

        llm = FakeLLM(self.SCRIPT)  # type: ignore[arg-type]
        agent = BrowserAgent(llm, StaticDriver(), max_steps=8)
        result = agent.run("Find my API key", start_url=url("index.html"))

        assert result.success
        assert result.steps_used == 5
        assert "ACME-4242-open" in result.answer
        assert "dashboard.html" in result.final_url
        assert len(result.actions) == 4

    def test_malformed_action_consumes_step_but_recovers(self) -> None:
        from byoa.llm import FakeLLM

        script = [
            "I should click something... not valid JSON",
            '{"action": "done", "answer": "gave up gracefully"}',
        ]
        agent = BrowserAgent(FakeLLM(script), StaticDriver(), max_steps=5)  # type: ignore[arg-type]
        result = agent.run("do nothing useful", start_url=url("index.html"))
        assert result.success
        assert result.steps_used == 2

    def test_max_steps_stops_run(self) -> None:
        from byoa.llm import FakeLLM

        # clicks on an unknown ref produce error observations forever
        endless = ['{"action": "click", "ref": "e3"}'] * 6
        agent = BrowserAgent(FakeLLM(endless), StaticDriver(), max_steps=3)  # type: ignore[arg-type]
        result = agent.run("loop forever", start_url=url("docs.html"))

        assert not result.success
        assert result.steps_used == 3
