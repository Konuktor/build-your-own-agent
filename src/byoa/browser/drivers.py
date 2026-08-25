"""Browser drivers: the boundary between agent decisions and a real browser.

``StaticDriver`` implements the full action protocol with zero dependencies:
it fetches HTML over ``file://`` or HTTP, parses it into :class:`PageState`,
navigates links, and submits forms as GET requests (the honest simplification
is documented in Chapter 09). ``PlaywrightDriver`` drives a real Chromium when
the optional ``playwright`` extra is installed — same interface, same agent.
"""

from __future__ import annotations

import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .dom import Element, FormInfo, PageState, parse_page


class DriverError(Exception):
    pass


class BrowserDriver(Protocol):
    def open(self, url: str) -> PageState: ...
    def state(self) -> PageState: ...
    def click(self, ref: str) -> str: ...
    def type_text(self, ref: str, text: str) -> str: ...
    @property
    def current_url(self) -> str: ...


def _fetch_html(url: str, *, timeout_s: float = 15.0) -> tuple[str, str]:
    """Fetch (final_url, html) for file:// and http(s):// URLs."""
    if url.startswith("file://"):
        path = Path(urllib.request.url2pathname(urllib.parse.urlparse(url).path))
        try:
            return url, path.read_text(encoding="utf-8")
        except OSError as exc:
            raise DriverError(f"cannot read {url}: {exc}") from exc

    request = urllib.request.Request(url, headers={"User-Agent": "byoa-browser-agent/0.1"})
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            return response.geturl(), response.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, ValueError) as exc:
        raise DriverError(f"cannot fetch {url}: {exc}") from exc


@dataclass
class StaticDriver:
    """Deterministic browser for local fixtures and tests."""

    start_url: str | None = None

    def __post_init__(self) -> None:
        self._state: PageState | None = None
        self._typed_values: dict[str, str] = {}  # ref -> typed text
        if self.start_url:
            self.open(self.start_url)

    # -- protocol ----------------------------------------------------------

    def open(self, url: str) -> PageState:
        final_url, html = _fetch_html(url)
        self._typed_values = {}
        self._state = parse_page(html, final_url)
        return self._state

    def state(self) -> PageState:
        if self._state is None:
            raise DriverError("no page open; call open() first")
        return self._state

    @property
    def current_url(self) -> str:
        return self.state().url

    def click(self, ref: str) -> str:
        element = self._find(ref)
        if element.tag == "a" and element.href:
            resolved = urllib.parse.urljoin(self.current_url, element.href)
            self.open(resolved)
            return f"navigated to {self.current_url}"
        if element.is_submit or (element.tag == "button"):
            return self._submit_form(element)
        return f"clicked {ref} (no navigation)"

    def type_text(self, ref: str, text: str) -> str:
        element = self._find(ref)
        if element.tag not in {"input", "textarea"}:
            return f"ERROR: {ref} is not an input field"
        self._typed_values[ref] = text
        return f"typed into {element.attributes.get('name', ref)}"

    # -- internals ---------------------------------------------------------

    def _find(self, ref: str) -> Element:
        for element in self.state().elements:
            if element.ref == ref:
                return element
        raise DriverError(f"unknown element ref {ref!r}")

    def _submit_form(self, button: Element) -> str:
        form = self._form_for(button)
        if form is None or not form.action:
            message = "no form action available"
            return message
        params: dict[str, str] = {}
        for field_name in form.fields:
            if not field_name:
                continue
            params[field_name] = ""
        for ref, value in self._typed_values.items():
            element = self._try_find(ref)
            if element is None:
                continue
            name = element.attributes.get("name")
            if name and name in params:
                params[name] = value
        base = urllib.parse.urljoin(self.current_url, form.action)
        query = urllib.parse.urlencode(params)
        target = f"{base}{'&' if '?' in base else '?'}{query}" if query else base
        self.open(target)
        return f"submitted; now at {self.current_url}"

    def _form_for(self, button: Element) -> FormInfo | None:
        """Return the form containing this button (single-form pages: the only one)."""
        forms = list(self.state().forms.values())
        if not forms:
            return None
        if len(forms) == 1:
            return forms[0]
        # Multiple forms: pick the one whose fields appear before the button.
        button_index = next(
            i for i, el in enumerate(self.state().elements) if el.ref == button.ref
        )
        best = None
        best_distance = 10**9
        for form in forms:
            for el_index, el in enumerate(self.state().elements):
                if el.attributes.get("type") != "submit":
                    continue
                distance = button_index - el_index
                if 0 <= distance < best_distance:
                    best_distance = distance
                    best = form
        return best

    def _try_find(self, ref: str) -> Element | None:
        try:
            return self._find(ref)
        except DriverError:
            return None


__all__ = ["BrowserDriver", "DriverError", "StaticDriver"]
