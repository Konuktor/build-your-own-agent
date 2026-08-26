# Golden-demo recording plan (10–20 s GIF / short video)

Record manually after launch; do not fake frames.

## Terminal setup

- Size: 120×28, font 15–16px monospace, dark background (#0D1117 pairs with
  the social preview), prompt reduced to `$`.
- Recorder: asciinema → `agg` for a crisp GIF, or any screen recorder at
  2× scroll speed. Keep total length ≤ 20 s.

## Command

```bash
python examples/golden_demo/run_demo.py
```

## Shot list (matches deterministic output)

1. (0–2 s) command typed, header banner visible
2. (2–5 s) `[plan] …` and `[search] grep 'def divide'` lines appear
3. (5–9 s) `[edit] calc.py`, first `[test] pytest` + `[verify] PASS`
4. (9–14 s) guard `[edit]`, second `[test]` + `[verify] PASS`,
   `Task completed in 8 steps.`
5. (14–20 s) final `calc.py` source scrolls into view; hold 1 s

## Placement

- README: embed GIF directly under the quick-start output excerpt.
- Social: crop to steps 2–5 for a 10 s loop.
