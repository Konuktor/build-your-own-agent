"""Step 1 — Page state: what the model actually sees.

Run: python chapters/09-browser-agent/step_01_page_state.py
"""

from __future__ import annotations

from pathlib import Path

from byoa.browser import parse_page

FIXTURES = Path(__file__).parent / "fixtures"


def main() -> None:
    html = (FIXTURES / "login.html").read_text(encoding="utf-8")
    state = parse_page(html, "file:///chapters/09/fixtures/login.html")

    print("=== exactly what the model receives ===\n")
    print(state.render_for_model())

    print("\n=== structured elements ===")
    for el in state.elements:
        print(f"  {el.ref}: <{el.tag}> {el.kind} name={el.attributes.get('name')!r}")


if __name__ == "__main__":
    main()
