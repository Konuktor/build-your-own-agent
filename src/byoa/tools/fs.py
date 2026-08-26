"""Workspace-scoped filesystem tools.

Every path a model provides is resolved and checked against the workspace
root before touching disk. This containment is the single most important
security property of a file-using agent.
"""

from __future__ import annotations

import difflib
import os
import re
import subprocess
from pathlib import Path
from typing import Any

from .base import Tool, ToolError

IGNORED_DIRS = {
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    "node_modules",
    ".mypy_cache",
    ".ruff_cache",
    ".pytest_cache",
}
DEFAULT_MAX_READ_CHARS = 40_000
DEFAULT_MAX_EDIT_CHARS = 200_000
DEFAULT_MAX_LIST_ENTRIES = 500


class Workspace:
    """Path authority for one agent session."""

    def __init__(
        self,
        root: Path,
        *,
        protected_files: tuple[str, ...] = (".env", ".env.*"),
        max_read_chars: int = DEFAULT_MAX_READ_CHARS,
        max_edit_chars: int = DEFAULT_MAX_EDIT_CHARS,
    ) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.protected_files = protected_files
        self.max_read_chars = max_read_chars
        self.max_edit_chars = max_edit_chars

    def resolve(self, user_path: str | os.PathLike[str]) -> Path:
        """Resolve ``user_path`` inside the workspace or raise ToolError.

        Blocks absolute escapes, ``..`` traversal, and symlink escapes after
        resolution.
        """
        raw = Path(user_path)
        candidate = raw if raw.is_absolute() else self.root / raw
        resolved = candidate.resolve()
        if not (resolved == self.root or self.root in resolved.parents):
            raise ToolError(
                f"path {user_path!r} escapes the workspace root {self.root}. "
                "All paths must stay inside the workspace."
            )
        for part in resolved.relative_to(self.root).parts:
            if self.is_protected_name(part):
                raise ToolError(
                    f"access to {part!r} is denied by policy"
                )
        return resolved

    def is_protected_name(self, name: str) -> bool:
        import fnmatch

        return any(fnmatch.fnmatch(name, pattern) for pattern in self.protected_files)


def _read_text_exact(path: Path) -> str:
    """Read keeping original line endings (no universal-newline translation).

    Using plain ``read_text`` would silently normalize CRLF to LF, corrupting
    Windows-authored files on save.
    """
    with path.open("r", encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def _write_text_exact(path: Path, text: str) -> None:
    """Write without newline translation so endings round-trip exactly."""
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def _walk(root: Path, max_depth: int) -> list[str]:
    entries: list[str] = []
    stack: list[tuple[Path, int]] = [(root, 0)]
    while stack:
        current, depth = stack.pop()
        try:
            children = sorted(current.iterdir(), key=lambda p: p.name)
        except OSError as exc:
            entries.append(f"(cannot list {current}: {exc})")
            continue
        for child in children:
            if child.name in IGNORED_DIRS:
                continue
            rel = child.relative_to(root).as_posix()
            entries.append(rel + ("/" if child.is_dir() else ""))
            if child.is_dir() and depth + 1 < max_depth:
                stack.append((child, depth + 1))
    return sorted(entries)


def list_files_tool(workspace: Workspace) -> Tool:
    def run(args: dict[str, Any]) -> str:
        target = workspace.resolve(args.get("path", "."))
        if not target.is_dir():
            raise ToolError(f"{args.get('path', '.')} is not a directory")
        entries = _walk(target, max_depth=int(args.get("max_depth", 4)))
        if not entries:
            return "(empty directory)"
        limit = int(args.get("limit", DEFAULT_MAX_LIST_ENTRIES))
        shown = entries[:limit]
        suffix = f"\n... ({len(entries) - limit} more)" if len(entries) > limit else ""
        return "\n".join(shown) + suffix

    return Tool(
        name="list_files",
        description="List files and directories under `path` inside the workspace.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative path, defaults to '.'"},
                "max_depth": {"type": "integer", "description": "Recursion depth, default 4"},
            },
            "additionalProperties": False,
        },
        func=run,
    )


def read_file_tool(workspace: Workspace) -> Tool:
    def run(args: dict[str, Any]) -> str:
        target = workspace.resolve(args["path"])
        if not target.is_file():
            raise ToolError(f"no such file: {args['path']}")
        text = _read_text_exact(target)
        limit = workspace.max_read_chars
        if len(text) > limit:
            head = text[: limit * 2 // 3]
            tail = text[-limit // 3 :]
            return f"{head}\n... [truncated {len(text) - limit} characters] ...\n{tail}"
        return text

    return Tool(
        name="read_file",
        description="Read a text file from the workspace and return its contents.",
        parameters={
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
            "additionalProperties": False,
        },
        func=run,
    )


def _diff_preview(old: str, new: str, path: str) -> str:
    diff = difflib.unified_diff(
        old.splitlines(keepends=True),
        new.splitlines(keepends=True),
        fromfile=f"a/{path}",
        tofile=f"b/{path}",
    )
    rendered = "".join(diff)
    return rendered if rendered else "(no textual changes)"


def write_file_tool(workspace: Workspace) -> Tool:
    def run(args: dict[str, Any]) -> str:
        path_arg: str = args["path"]
        content: str = args["content"]
        target = workspace.resolve(path_arg)
        old = _read_text_exact(target) if target.exists() else ""
        target.parent.mkdir(parents=True, exist_ok=True)
        _write_text_exact(target, content)
        preview = _diff_preview(old, content, path_arg)
        return (
            f"wrote {path_arg} ({len(content.encode('utf-8'))} bytes)\n"
            + preview[:2000]
        )

    return Tool(
        name="write_file",
        description=(
            "Create or overwrite a file with `content`. Returns a unified diff "
            "of the change. Parent directories are created automatically."
        ),
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["path", "content"],
            "additionalProperties": False,
        },
        func=run,
    )


def apply_edit_tool(workspace: Workspace) -> Tool:
    def run(args: dict[str, Any]) -> str:
        path_arg: str = args["path"]
        old_string: str = args["old_string"]
        new_string: str = args["new_string"]
        replace_all: bool = bool(args.get("replace_all", False))
        target = workspace.resolve(path_arg)
        if not target.is_file():
            raise ToolError(f"no such file: {path_arg}")
        text = _read_text_exact(target)
        if len(text) > workspace.max_edit_chars:
            raise ToolError(
                f"{path_arg} is too large to edit "
                f"({len(text)} > {workspace.max_edit_chars} chars); "
                "rewrite it with write_file instead"
            )
        count = text.count(old_string)
        if count == 0:
            raise ToolError("old_string not found in file; re-read the file and copy it exactly")
        if count > 1 and not replace_all:
            raise ToolError(
                f"old_string matches {count} locations; provide more surrounding context "
                "or set replace_all=true"
            )
        count = 1 if replace_all else -1
        updated = (
            text.replace(old_string, new_string)
            if replace_all
            else text.replace(old_string, new_string, 1)
        )
        _ = count
        target.write_text(updated, encoding="utf-8")
        return f"edited {path_arg}\n" + _diff_preview(text, updated, path_arg)[:2000]

    return Tool(
        name="apply_edit",
        description=(
            "Replace an exact `old_string` with `new_string` in a file. "
            "old_string must match exactly once unless replace_all=true."
        ),
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "old_string": {"type": "string"},
                "new_string": {"type": "string"},
                "replace_all": {"type": "boolean"},
            },
            "required": ["path", "old_string", "new_string"],
            "additionalProperties": False,
        },
        func=run,
    )


def grep_search_tool(workspace: Workspace) -> Tool:
    def run(args: dict[str, Any]) -> str:
        import re

        pattern: str = args["pattern"]
        glob_suffix: str | None = args.get("glob")
        try:
            regex = re.compile(pattern)
        except re.error as exc:
            raise ToolError(f"invalid regular expression: {exc}") from exc
        base = workspace.resolve(args.get("path", "."))
        matches: list[str] = []
        for rel in _walk(base if base.is_dir() else base.parent, max_depth=8):
            full = workspace.root / rel
            if glob_suffix and not rel.replace("\\", "/").endswith(glob_suffix.lstrip("*")):
                continue
            if not full.is_file():
                continue
            if any(workspace.is_protected_name(part) for part in Path(rel).parts):
                continue
            try:
                text = full.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            if "\x00" in text:
                continue
            for line_number, line in enumerate(text.splitlines(), start=1):
                if regex.search(line):
                    matches.append(f"{rel}:{line_number}: {line.strip()}")
                    if len(matches) >= 100:
                        break
            if len(matches) >= 100:
                break
        if not matches:
            return f"no matches for /{pattern}/"
        return "\n".join(matches)

    return Tool(
        name="grep_search",
        description=(
            "Search file contents with a Python regular expression. "
            "Returns `path:line: text` matches."
        ),
        parameters={
            "type": "object",
            "properties": {
                "pattern": {"type": "string"},
                "glob": {
                    "type": "string",
                    "description": "Filename suffix filter, e.g. '.py' or '.md'",
                },
                "path": {"type": "string", "description": "Subdirectory to search, default '.'"},
            },
            "required": ["pattern"],
            "additionalProperties": False,
        },
        func=run,
    )


def file_tools(workspace: Workspace) -> list[Tool]:
    """The standard filesystem toolset used by the coding agent."""
    return [
        list_files_tool(workspace),
        read_file_tool(workspace),
        write_file_tool(workspace),
        apply_edit_tool(workspace),
        grep_search_tool(workspace),
    ]


# ---------------------------------------------------------------------------
# Repository introspection tools (lightweight by design — no index framework)
# ---------------------------------------------------------------------------

_SYMBOL_RE = re.compile(r"^(?:\s*)(def|class|function|interface|struct)\s+([A-Za-z_][\w]*)")
_SYMBOL_SUFFIXES = (".py", ".js", ".ts", ".go", ".rs")


def symbol_search_tool(workspace: Workspace) -> Tool:
    """Find function/class-like definitions without a code indexer."""

    def run(args: dict[str, Any]) -> str:
        pattern: str = args["query"]
        regex = re.compile(pattern, re.IGNORECASE)
        hits: list[str] = []
        for rel in _walk(workspace.root, max_depth=8):
            if not rel.endswith(_SYMBOL_SUFFIXES):
                continue
            full = workspace.root / rel
            try:
                text = full.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            for line_number, line in enumerate(text.splitlines(), start=1):
                match = _SYMBOL_RE.match(line)
                if match and regex.search(match.group(2)):
                    hits.append(f"{rel}:{line_number}: {match.group(1)} {match.group(2)}")
                    if len(hits) >= 80:
                        break
            if len(hits) >= 80:
                break
        return "\n".join(hits) if hits else f"no symbols matching /{pattern}/"

    return Tool(
        name="symbol_search",
        description=(
            "Find definitions (def/class/...) whose name matches a regular "
            "expression. Cheaper than grep for locating code entities."
        ),
        parameters={
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
            "additionalProperties": False,
        },
        func=run,
    )


def repo_summary_tool(workspace: Workspace) -> Tool:
    def run(args: dict[str, Any]) -> str:
        entries = _walk(workspace.root, max_depth=int(args.get("max_depth", 3)))
        files = [e for e in entries if not e.endswith("/")]
        total_lines = 0
        by_suffix: dict[str, int] = {}
        for rel in files[:400]:
            full = workspace.root / rel
            try:
                lines = sum(1 for _ in full.open(encoding="utf-8", errors="ignore"))
            except OSError:
                continue
            total_lines += lines
            suffix = Path(rel).suffix or "(none)"
            by_suffix[suffix] = by_suffix.get(suffix, 0) + 1
        top = ", ".join(f"{k}:{v}" for k, v in sorted(by_suffix.items(), key=lambda kv: -kv[1])[:8])
        return (
            f"files: {len(files)}\nlines(total, first 400): {total_lines}\n"
            f"by type: {top}\n\ntree:\n" + "\n".join(entries[:120])
        )

    return Tool(
        name="repo_summary",
        description="Overview of the repository: file count, sizes by type, shallow tree.",
        parameters={
            "type": "object",
            "properties": {"max_depth": {"type": "integer"}},
            "additionalProperties": False,
        },
        func=run,
    )


def vcs_snapshot_tool(workspace: Workspace) -> Tool:
    """Read-only git status + diff stat. Fails softly outside a git repo."""

    def run(args: dict[str, Any]) -> str:
        if not (workspace.root / ".git").exists():
            return "not a git repository"
        try:
            status = subprocess.run(
                ["git", "-C", str(workspace.root), "status", "--porcelain=v1"],
                capture_output=True, text=True, timeout=10,
            )
            diff = subprocess.run(
                ["git", "-C", str(workspace.root), "diff", "--stat"],
                capture_output=True, text=True, timeout=10,
            )
        except subprocess.TimeoutExpired:
            raise ToolError("git timed out") from None
        if status.returncode != 0:
            return f"git failed: {status.stderr.strip()[:200]}"
        changed = [line for line in status.stdout.splitlines() if line.strip()]
        stat = diff.stdout.strip()[:1000]
        suffix = f"\n\ndiffstat:\n{stat}" if stat else ""
        body = "\n".join(changed[:40])
        return f"changed ({len(changed)}):\n{body}" + suffix

    return Tool(
        name="vcs_snapshot",
        description="Read-only git status (porcelain) plus diff --stat for the workspace.",
        parameters={"type": "object", "properties": {}, "additionalProperties": False},
        func=run,
    )

