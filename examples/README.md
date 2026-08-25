# Examples

Runnable entry points that reuse the package. The *teaching* lives in
`chapters/`; these scripts exist to demo the flagships quickly.

| Example | Command | Needs API key? |
|---|---|---|
| Coding agent (scripted end-to-end) | `python chapters/04-coding-agent/final.py --demo` | no |
| Deep research report | `python chapters/08-deep-research/final.py` | no |
| Research fabrication defense | `python chapters/08-deep-research/final.py --fabricate` | no |
| Browser agent login flow | `python chapters/09-browser-agent/final.py` | no |
| Same on real Chromium | `python chapters/09-browser-agent/final.py --engine playwright` | no (needs `[browser]` extra) |
| Agent evals | `python scripts/run_evals.py` | no |
| Chat REPL | `byoa-chat --scripted` / `byoa-chat` | optional |
| Coding agent CLI | `byoa-agent "<task>" --workspace examples/demo_repo --allow 'pytest*'` | yes |

## demo_repo

`examples/demo_repo/` is a tiny calculator project (`calc.py` + `test_calc.py`)
used as the controlled workspace for coding-agent demos. The scripted chapter
demo always copies it to a temp directory first, so this fixture stays clean.
