"""DOM observation for browser agents: turn HTML into a stable element list.

A browser agent cannot see raw HTML well: it needs a *state summary* —
title, readable text, and the interactive elements with stable references
(``e1``, ``e2``, ...). The model picks actions by reference; the driver
executes them. Parsing here uses only ``html.parser`` from the stdlib.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser

INTERACTIVE_INPUT_TYPES = {
    "text",
    "email",
    "password",
    "search",
    "tel",
    "url",
    "number",
    "checkbox",
    "radio",
    "submit",
}


@dataclass
class Element:
    ref: str  # "e1", "e2", ...
    tag: str  # "a", "button", "input", "textarea"
    kind: str  # human-readable role, e.g. "link", "button", "textbox"
    name: str  # best available label (text, aria-label, placeholder...)
    attributes: dict[str, str] = field(default_factory=dict)

    @property
    def href(self) -> str | None:
        return self.attributes.get("href")

    @property
    def is_submit(self) -> bool:
        return self.attributes.get("type") == "submit"


@dataclass
class FormInfo:
    """One <form>; StaticDriver submits these as GET requests."""

    id: str
    action: str
    fields: list[str] = field(default_factory=list)


@dataclass
class PageState:
    """One observation of a page. ``epoch`` increments on every navigation so
    stale element references can be detected explicitly instead of silently
    addressing whatever now occupies that slot."""

    url: str
    title: str
    text: str
    elements: list[Element]
    forms: dict[str, FormInfo]
    epoch: int = 0

    def render_for_model(self, *, max_text_chars: int = 1200) -> str:
        lines = [f"URL: {self.url}", f"Title: {self.title}", "", self.text[:max_text_chars]]
        if len(self.text) > max_text_chars:
            lines.append("... (text truncated)")
        lines.append("")
        lines.append("Interactive elements:")
        for el in self.elements:
            label = el.name.strip() or "(no label)"
            extra = ""
            if el.kind == "textbox":
                extra = f" placeholder={el.attributes.get('placeholder', '')!r}"
            lines.append(f"[{el.ref}] {el.kind}: {label!r}{extra}")
        return "\n".join(lines)


class _DomBuilder(HTMLParser):
    """Collects headings/text and interactive elements in document order."""

    TEXT_TAGS = {"p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "td", "th"}
    SKIP_CONTENT = {"script", "style"}

    def __init__(self) -> None:
        super().__init__()
        self.title = ""
        self.text_parts: list[str] = []
        self.elements: list[Element] = []
        self.forms: dict[str, FormInfo] = {}
        self._skip_depth = 0
        self._in_title = False
        self._form_stack: list[str] = []
        self._form_counter = 0
        self._element_counter = 0
        self._capturing = False
        self._capture_buffer: list[str] = []

    # -- helpers ----------------------------------------------------------

    def _next_ref(self) -> str:
        self._element_counter += 1
        return f"e{self._element_counter}"

    @staticmethod
    def _kind(tag: str, attrs: dict[str, str]) -> str:
        if tag == "a":
            return "link"
        if tag == "textarea":
            return "textbox"
        if tag == "input":
            input_type = attrs.get("type", "text")
            return "button" if input_type == "submit" else "textbox"
        return "button"

    # -- parser hooks ------------------------------------------------------

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {k: (v or "") for k, v in attrs}
        if tag in self.SKIP_CONTENT:
            self._skip_depth += 1
            return
        if tag == "title":
            self._in_title = True
            return
        if tag == "form":
            self._form_counter += 1
            form_id = attributes.get("id") or f"__form{self._form_counter}"
            self._form_stack.append(form_id)
            self.forms[form_id] = FormInfo(
                id=form_id,
                action=attributes.get("action", ""),
            )
            return

        if tag == "input":
            input_type = attributes.get("type", "text")
            if input_type in INTERACTIVE_INPUT_TYPES:
                ref = self._next_ref()
                label = (
                    attributes.get("aria-label")
                    or attributes.get("value")
                    or attributes.get("name")
                    or ""
                )
                self.elements.append(
                    Element(
                        ref=ref,
                        tag="input",
                        kind=self._kind(tag, attributes),
                        name=label,
                        attributes=attributes,
                    )
                )
                if self._form_stack and input_type != "submit":
                    form_id = self._form_stack[-1]
                    self.forms[form_id].fields.append(attributes.get("name", ""))
            return

        if tag in {"a", "button", "textarea"}:
            ref = self._next_ref()
            label = (
                attributes.get("aria-label")
                or attributes.get("value")
                or attributes.get("name")
                or ""
            )
            self._start_capture()
            self.elements.append(
                Element(
                    ref=ref,
                    tag=tag,
                    kind=self._kind(tag, attributes),
                    name=label,
                    attributes={**attributes, "__capture": "1"},
                )
            )
            return

        if tag in self.TEXT_TAGS:
            self._start_capture()

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP_CONTENT and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if tag == "title":
            self._in_title = False
            return
        if tag == "form" and self._form_stack:
            self._form_stack.pop()
            return
        if tag == "a":
            self._flush_capture(is_link=True)
            return
        if tag in {"button", "textarea"}:
            self._flush_capture(is_link=False)
            return
        if tag in self.TEXT_TAGS and self._capturing:
            captured = self._pop_capture()
            if captured and captured not in self.title:
                self.text_parts.append(captured)

    def handle_data(self, data: str) -> None:
        stripped = data.strip()
        if self._in_title and stripped:
            self.title = stripped if not self.title else f"{self.title} {stripped}"
            return
        if self._skip_depth:
            return
        if self._capturing:
            self._capture_buffer.append(data)

    def _start_capture(self) -> None:
        self._capturing = True
        self._capture_buffer = []

    def _pop_capture(self) -> str:
        captured = " ".join("".join(self._capture_buffer).split())
        self._capturing = False
        self._capture_buffer = []
        return captured

    def _flush_capture(self, *, is_link: bool) -> None:
        captured = self._pop_capture()
        if is_link:
            target = next(
                (
                    el
                    for el in reversed(self.elements)
                    if el.tag == "a" and el.attributes.get("__capture") == "1"
                ),
                None,
            )
            if target is not None:
                target.name = target.name or captured
                target.attributes["__capture"] = ""


def parse_page(html: str, url: str, *, epoch: int = 0) -> PageState:
    builder = _DomBuilder()
    builder.feed(html)
    builder.close()

    elements = [
        Element(ref=el.ref, tag=el.tag, kind=el.kind, name=el.name, attributes=el.attributes)
        for el in builder.elements
    ]
    for el in elements:
        el.attributes.pop("__capture", None)

    return PageState(
        url=url,
        title=builder.title,
        text="\n".join(builder.text_parts),
        elements=elements,
        forms=builder.forms,
        epoch=epoch,
    )


__all__ = ["Element", "FormInfo", "PageState", "parse_page"]
