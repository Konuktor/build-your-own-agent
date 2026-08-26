"""Optional Playwright-backed driver (same protocol as StaticDriver).

Install with ``pip install -e ".[browser]"`` and run ``playwright install
chromium`` once. Everything the browser-agent loop needs is implemented by
reading DOM state through one JS evaluation, keeping observations identical
in shape to the StaticDriver's.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .dom import Element, PageState, parse_page
from .drivers import StaleElementError

SNAPSHOT_JS = """
() => {
  const nodes = Array.from(document.querySelectorAll('a[href], button, input, textarea'));
  const elements = nodes.map((el) => {
    const rect = el.getBoundingClientRect();
    return {
      tag: el.tagName.toLowerCase(),
      type: el.getAttribute('type') || '',
      href: el.getAttribute('href') || '',
      name: el.getAttribute('name') || '',
      ariaLabel: el.getAttribute('aria-label') || '',
      placeholder: el.getAttribute('placeholder') || '',
      value: el.value !== undefined ? String(el.value) : '',
      text: (el.innerText || '').trim().slice(0, 120),
    };
  });
  return {
    title: document.title,
    text: (document.body ? document.body.innerText : '').trim(),
    url: location.href,
    elements,
  };
}
"""


class PlaywrightUnavailable(Exception):
    pass


@dataclass
class PlaywrightDriver:
    """Drives a real Chromium via Playwright. Requires the ``browser`` extra."""

    headless: bool = True

    def __post_init__(self) -> None:
        try:
            from playwright.sync_api import sync_playwright  # noqa: F401
        except ImportError as exc:
            raise PlaywrightUnavailable(
                "playwright is not installed. Install it with "
                '`pip install -e ".[browser]" && playwright install chromium`, '
                "or use StaticDriver for offline work."
            ) from exc
        self._pw: Any = None
        self._browser: Any = None
        self._page: Any = None
        self._html_cache = ""
        self._epoch = 0
        self._history: list[str] = []

    def __enter__(self) -> PlaywrightDriver:
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=self.headless)
        self._page = self._browser.new_page()
        return self

    def __exit__(self, *exc: object) -> None:
        import contextlib

        with contextlib.suppress(Exception):
            if self._page is not None:
                self._page.close()
        with contextlib.suppress(Exception):
            if self._browser is not None:
                self._browser.close()
        with contextlib.suppress(Exception):
            if self._pw is not None:
                self._pw.stop()

    # -- BrowserDriver protocol -------------------------------------------

    def open(self, url: str) -> PageState:
        if self._page is None:
            raise PlaywrightUnavailable("use 'with PlaywrightDriver() as driver:'")
        if self._page.url not in ("about:blank",) :
            self._history.append(self._page.url)
        response = self._page.goto(url, wait_until="domcontentloaded", timeout=30_000)
        final_url = response.url if response else url
        html = self._page.content()
        self._html_cache = html
        self._epoch += 1
        return self._build_state(final_url, epoch=self._epoch)

    def state(self) -> PageState:
        if self._page is None:
            raise PlaywrightUnavailable("no open page")
        self._html_cache = self._page.content()
        return self._build_state(self._page.url, epoch=self._epoch)

    def back(self) -> PageState:
        if self._page is None:
            raise PlaywrightUnavailable("no open page")
        self._page.go_back(wait_until="domcontentloaded")
        self._epoch += 1
        return self.state()

    def wait(self, *, timeout_ms: int = 1000) -> str:
        if self._page is None:
            raise PlaywrightUnavailable("no open page")
        self._page.wait_for_timeout(timeout_ms)
        return f"waited {timeout_ms}ms"

    @property
    def current_url(self) -> str:
        if self._page is None:
            raise PlaywrightUnavailable("no open page")
        return self._page.url

    def click(self, ref: str, *, expected_epoch: int | None = None) -> str:
        self._check_epoch(expected_epoch)
        element = self._find(ref)
        locator = self._locator_for(element)
        if locator is None:
            return f"ERROR: cannot locate {ref}"
        try:
            locator.click(timeout=5_000)
            self._page.wait_for_load_state("domcontentloaded")
            return f"clicked {ref}; now at {self.current_url}"
        except Exception as exc:  # playwright errors become observations
            return f"ERROR: click failed: {exc}"

    def type_text(
        self, ref: str, text: str, *, expected_epoch: int | None = None
    ) -> str:
        self._check_epoch(expected_epoch)
        element = self._find(ref)
        if element.tag not in {"input", "textarea"}:
            return f"ERROR: {ref} is not an input field"
        locator = self._locator_for(element)
        if locator is None:
            return f"ERROR: cannot locate {ref}"
        try:
            locator.fill(text, timeout=5_000)
            return f"typed into {element.attributes.get('name', ref)}"
        except Exception as exc:
            return f"ERROR: typing failed: {exc}"

    def extract_text(
        self, ref: str | None = None, *, expected_epoch: int | None = None
    ) -> str:
        if expected_epoch is not None and expected_epoch != self._epoch:
            raise StaleElementError(
                f"observation epoch {expected_epoch} stale "
                f"(current {self._epoch})"
            )
        if ref is None:
            return self.state().text
        element = self._find(ref)
        return element.name or self.state().text

    def _check_epoch(self, expected_epoch: int | None) -> None:
        if expected_epoch is not None and expected_epoch != self._epoch:
            raise StaleElementError(
                f"observation epoch {expected_epoch} stale "
                f"(current {self._epoch}); re-observe before acting"
            )

    # -- internals ---------------------------------------------------------

    def _build_state(self, url: str, *, epoch: int = 0) -> PageState:
        snapshot = self._page.evaluate(SNAPSHOT_JS)
        parsed = parse_page(self._html_cache, url)

        elements: list[Element] = []
        for index, raw in enumerate(snapshot["elements"], start=1):
            attributes = {
                "type": raw.get("type", ""),
                "href": raw.get("href", ""),
                "name": raw.get("name", ""),
                "placeholder": raw.get("placeholder", ""),
            }
            label = (
                raw.get("ariaLabel")
                or raw.get("text")
                or raw.get("value")
                or attributes["name"]
                or ""
            )
            kind = {
                ("a"): "link",
                ("button"): "button",
                ("textarea"): "textbox",
            }.get(raw.get("tag"), "button" if attributes["type"] == "submit" else "textbox")
            elements.append(
                Element(
                    ref=f"e{index}",
                    tag=raw.get("tag"),
                    kind=kind,
                    name=label,
                    attributes=attributes,
                )
            )
        return PageState(
            url=snapshot.get("url", url),
            title=snapshot.get("title", ""),
            text=snapshot.get("text", ""),
            elements=elements,
            forms=parsed.forms,
            epoch=epoch,
        )

    def _find(self, ref: str) -> Element:
        for element in self.state().elements:
            if element.ref == ref:
                return element
        raise KeyError(f"unknown element ref {ref!r}")

    def _locator_for(self, element: Element):  # type: ignore[no-untyped-def]
        nth = int(element.ref[1:]) - 1
        selector = "a[href], button, input, textarea"
        return self._page.locator(selector).nth(nth)


__all__ = ["PlaywrightDriver", "PlaywrightUnavailable"]
