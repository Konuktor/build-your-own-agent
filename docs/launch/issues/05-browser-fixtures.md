## Browser fixture expansion (static + Playwright parity)

**Problem**: Browser fixtures cover login/nav/dynamic/similar-buttons. Real
agents also meet checkboxes, selects, iframes-lite patterns, and multiple
forms on one page.

**Scope**: Extend StaticDriver + fixtures for `<select>`, checkbox toggling,
and two-form pages; keep PlaywrightDriver in behavioral parity where the
DOM allows; document remaining JS-only limits honestly.

**Definition of done**: new fixtures under tests/fixtures/site/, driver
tests for each pattern, README section 7 updated.

**Files**: `src/byoa/browser/*`, `tests/fixtures/site/`,
`tests/test_browser*.py`.
