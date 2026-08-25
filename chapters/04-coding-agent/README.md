# Chapter 04 — Build Your Own Coding Agent

**Flagship project #1.** Assemble everything so far into a terminal coding
agent that can inspect, edit, run, and verify work in a repository.

> This is an educational coding-agent implementation built from first
> principles. It shares *concepts* with modern commercial coding agents
> (workspace tools, allow-listed shell, task lists, verification) but is not
> affiliated with or derived from any proprietary product.

---

## 1. What we are building

```text
              ┌──────────────┐
              │     LLM      │
              └──────┬───────┘
                     │  tool calls + observations
              ┌──────▼───────┐
              │  Agent Loop  │   (ch02) + context fitting (ch03)
              └──────┬───────┘
                     │
          ┌──────────┼───────────┐
          ▼          ▼           ▼
       Files       Search       Shell        ← tools (ch01)
    list/read/    grep          run_command
    write/edit                  (allow-list!)
          │          │           │
          └──────────┼───────────┘
                     ▼
                 Task list (todos)
                     │
               Verification
               (run tests, read diff)
```

## 2. Why this architecture

- **Workspace containment** — every path is resolved against a root; escapes
  are refused (`Workspace.resolve`, `src/byoa/tools/fs.py`). This is the #1
  safety property of file-using agents.
- **Allow-listed shell** — commands run only if they match human-configured
  patterns; child processes get a minimal environment (no API keys leak);
  output and runtime are capped (`ShellPolicy`).
- **Observable edits** — `write_file`/`apply_edit` return unified diffs, so
  the trace shows *what changed*, not just that something did.
- **Task list** — `todo_write`/`todo_read` make the plan inspectable by humans
  at any moment.
- **Verification** — the agent runs tests itself before claiming success
  (generalized in Chapter 05).

## 3. Implementation map

| Piece | Location |
|---|---|
| assembly | `src/byoa/agent/coding.py` (`CodingAgent`) |
| CLI | `byoa-agent` → `src/byoa/cli/coding_agent.py` |
| demo repository | `examples/demo_repo/` (tiny calculator project) |

## 4. Run it

```bash
# Offline scripted demo: agent inspects -> modifies -> verifies in demo_repo
python chapters/04-coding-agent/final.py --demo

# Steps
python chapters/04-coding-agent/step_01_workspace_tools.py
python chapters/04-coding-agent/step_02_shell_policy.py
python chapters/04-coding-agent/step_03_assemble_agent.py --demo

# With your own model:
export BYOA_API_KEY=... BYOA_MODEL=...
byoa-agent "add a divide function to calc.py with tests" \
    --workspace examples/demo_repo \
    --allow 'pytest*' --allow 'python *'
```

## 5. Expected behavior

The demo prints a full trace: listing files, reading `calc.py`, editing,
updating the todo list, then running a Python check whose `exit_code=0` is
visible in the trace before the final summary.

## 6. Failure modes & defenses

| Threat | Defense |
|---|---|
| path traversal `../../etc/passwd` | resolve+containment check refuses |
| reading secrets (`.env`) | protected-file policy denies by default |
| destructive shell command | not in allow-list → `DENIED` observation |
| runaway command | hard timeout, killed process |
| infinite agent loop | `max_turns` bound |
| secret leakage to subprocesses | sanitized child environment |

## 7. Exercises

1. Extend the demo repo with a failing test; watch the agent's verification
   catch its own mistake (then do Chapter 05).
2. Add a `git_diff` tool using the shell policy (`--allow 'git diff*'`).
3. Try to trick the agent into reading `.env` via `grep_search`; observe the
   refusal path.

## Next

Chapter 05 — turn "run tests at the end" into explicit plan/verify gates.
