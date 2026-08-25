"""Step 2 — The StaticDriver: navigation and forms without a browser.

Run: python chapters/09-browser-agent/step_02_driver_actions.py

Links navigate; submitting a form builds a GET request from typed values.
The URL after submission is printed — watch your credentials appear as query
parameters. That is why the fixtures are local files and the docs warn you
about real sites.
"""

from __future__ import annotations

from pathlib import Path

from byoa.browser import StaticDriver

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def main() -> None:
    driver = StaticDriver()
    state = driver.open((FIXTURES / "index.html").as_uri())
    print("opened:", state.title)

    sign_in_ref = next(el.ref for el in driver.state().elements if "Sign in" in el.name)
    print("\nclick", sign_in_ref, "->", driver.click(sign_in_ref))

    refs = {el.attributes.get("name"): el.ref for el in driver.state().elements}
    print("type:", driver.type_text(refs["username"], "ada@acme.test"))
    print("type:", driver.type_text(refs["password"], "hunter2"))

    submit_ref = next(el.ref for el in driver.state().elements if el.is_submit)
    print("\nsubmit:", driver.click(submit_ref))
    print("\nlanded on:", driver.state().title)
    print("API key visible on page:", "ACME-4242-open" in driver.state().text)


if __name__ == "__main__":
    main()
