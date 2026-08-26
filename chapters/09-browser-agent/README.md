# Chapter 09 — Build Your Own Browser Agent

**Flagship project #3.** An agent that observes a web page as structured
state and acts on it — click, type, navigate — until the goal is met.

> Real websites are complex and adversarial; automating them is a
> responsibility. All tests and demos here run against **local fixture
> pages only**. Point this at real sites only with permission, and read
> `SECURITY.md` first.

---

## 1. What we are building

```text
        ┌─────────────────────────────────────────────┐
        │              BrowserAgent                   │
        │                                             │
goal ──▶│ observe = render(PageState) ──┐             │
        │   ▲                           ▼             │
        │   │                    LLM picks ONE action  │
        │   │                    {"action": "click",   │
        │   │                     "ref": "e2"}         │
        │   │                           │             │
        │   └────── driver.execute ◀───┘             │
        └─────────────────────────────────────────────┘
```

Three families of browser agents exist:

| Family | Observes | Strengths | Costs |
|---|---|---|---|
| DOM-based (ours) | accessibility tree / elements | cheap, fast, testable | misses canvas/visuals |
| Vision-based | screenshots + coordinates | sees everything humans do | slow, expensive, brittle coords |
| Hybrid | both | robust + cheap fallback | most engineering |

v0.1 is deliberately **DOM-first**: it teaches the loop cleanly.

## 2. The pieces (`src/byoa/browser/`)

- `dom.py` — stdlib HTML parser → `PageState`: title, readable text,
  interactive elements with stable refs `[e1] [e2] ...`
- `drivers.py` — `BrowserDriver` protocol;
  - `StaticDriver`: file:// + HTTP fetch, link navigation, GET form submits.
    Honest simplification: forms submit as GET with visible params; no JS runs.
  - `PlaywrightDriver` (optional extra): real Chromium behind the same protocol.
- `agent.py` — the act loop; actions are JSON so parsing is mechanical and
  malformed actions become feedback instead of crashes.

## 3. Run

```bash
# Offline steps against local fixtures:
python chapters/09-browser-agent/step_01_page_state.py
python chapters/09-browser-agent/step_02_driver_actions.py
python chapters/09-browser-agent/step_03_browser_agent.py

# Full scripted login flow:
python chapters/09-browser-agent/final.py

# Same agent on real Chromium (optional):
pip install -e ".[browser]" && playwright install chromium
python chapters/09-browser-agent/final.py --engine playwright
```

## 4. Expected behavior

The final demo signs into the local fixture portal: home → "Sign in" → type
credentials → submit → read the API key from the dashboard → answer done.

## 5. Failure modes

| Failure | Handling |
|---|---|
| model emits prose instead of JSON | step consumed, error fed back |
| ref doesn't exist (page changed) | `ERROR: unknown element ref` observation |
| navigation fails (404/offline) | DriverError → observation → replan |
| infinite clicking | `max_steps` bound |

## 6. Exercises

1. Add an `extract` action returning selected text to the model explicitly.
2. Extend `StaticDriver` to handle `<select>` elements.
3. Swap in PlaywrightDriver and compare observations between engines on the
   same fixtures — note any differences in refs or text extraction.

## Next

See ROADMAP.md for what v0.2+ adds (vision, subagents, MCP, evals).

---

## 7. Deepening: stale refs, richer actions, risk classes, dynamic pages

### 7.1 The observation→action epoch contract

Every `PageState` carries an `epoch` that increments on each navigation.
Actions accept `expected_epoch=`; a mismatch raises `StaleElementError`
("observation stale — re-observe") instead of silently clicking whatever now
occupies `[eN]`. The agent always re-observes before acting, so its own loop
is safe; the guard protects hosts/tests that hold old states.

### 7.2 Full action set

| Action | Risk class (for permission gates) |
|---|---|
| extract, wait, done | `read_only` |
| navigate, click, type, back | `state_changing` |

Destructive semantics (e.g. submitting a *delete* form) are a policy layer
on top of click — drivers cannot know intent. Chapter 13 builds gates on
this vocabulary.

### 7.3 Dynamic content

- `StaticDriver`: JS never executes (`setTimeout` bodies are parsed out) —
  tested as a documented boundary.
- `PlaywrightDriver`: real Chromium; fixture `dynamic.html` renders an
  element after 300ms; the test waits for `#late` and finds
  "BUILD-77 green". Skips cleanly without the browser extra.

### 7.4 Similar-button fixtures

`similar.html` has three identically-labeled buttons; refs stay distinct and
only the in-form submit navigates.

```bash
pytest tests/test_browser.py tests/test_browser_deep.py tests/test_browser_playwright.py
```
