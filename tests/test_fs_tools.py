from __future__ import annotations

from pathlib import Path

import pytest

from byoa.tools import Workspace, file_tools
from byoa.tools.base import ToolError
from byoa.tools.fs import (
    apply_edit_tool,
    repo_summary_tool,
    symbol_search_tool,
    vcs_snapshot_tool,
)


@pytest.fixture()
def ws(tmp_path: Path) -> Workspace:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("def main():\n    return 42\n")
    (tmp_path / ".env").write_text("SECRET=1\n")
    return Workspace(tmp_path)


@pytest.fixture()
def tools(ws: Workspace) -> dict[str, object]:
    registry_tools = file_tools(ws)
    return {t.name: t for t in registry_tools}


class TestPathContainment:
    def test_relative_paths_resolve_inside(self, ws: Workspace) -> None:
        assert ws.resolve("src/app.py") == ws.root / "src" / "app.py"

    def test_traversal_blocked(self, ws: Workspace) -> None:
        with pytest.raises(ToolError, match="escapes the workspace"):
            ws.resolve("../outside.txt")

    def test_absolute_escape_blocked(self, ws: Workspace, tmp_path_factory: object) -> None:
        with pytest.raises(ToolError, match="escapes"):
            ws.resolve("/etc/passwd")

    def test_symlink_escape_blocked(self, ws: Workspace, tmp_path: Path) -> None:
        outside = tmp_path.parent / "outside_secret.txt"
        outside.write_text("secret")
        link = ws.root / "innocent.txt"
        link.symlink_to(outside)
        with pytest.raises(ToolError, match="escapes"):
            ws.resolve("innocent.txt")

    def test_env_protected(self, ws: Workspace) -> None:
        with pytest.raises(ToolError, match="denied by policy"):
            ws.resolve(".env")


class TestFileTools:
    def _run(self, tools: dict[str, object], name: str, args: dict[str, object]) -> str:
        func = tools[name].func
        assert callable(func)
        result = func(args)
        return str(result)

    def test_list_files(self, tools: dict[str, object]) -> None:
        out = self._run(tools, "list_files", {})
        assert "src/" in out and "src/app.py" in out

    def test_read_file(self, tools: dict[str, object]) -> None:
        out = self._run(tools, "read_file", {"path": "src/app.py"})
        assert "return 42" in out

    def test_read_missing_file_is_toolerror(self, tools: dict[str, object]) -> None:
        from byoa.tools import ToolError as TE

        with pytest.raises(TE):
            self._run(tools, "read_file", {"path": "missing.py"})

    def test_write_then_read_roundtrip(self, tools: dict[str, object], tmp_path: Path) -> None:
        self._run(tools, "write_file", {"path": "docs/new.md", "content": "# hi"})
        assert (tmp_path / "docs" / "new.md").read_text() == "# hi"
        diff_out = self._run(
            tools,
            "write_file",
            {"path": "docs/new.md", "content": "# hello"},
        )
        assert "-# hi" in diff_out and "+# hello" in diff_out

    def test_apply_edit_requires_unique_match(self, ws: Workspace, tmp_path: Path) -> None:
        from byoa.tools import ToolError as TE

        registry_tools = {t.name: t for t in file_tools(ws)}
        dup = ws.root / "dup.txt"
        dup.write_text("x\nx\n")
        with pytest.raises(TE, match="matches 2 locations"):
            self._run(
                registry_tools,
                "apply_edit",
                {"path": "dup.txt", "old_string": "x", "new_string": "y"},
            )

    def test_apply_edit_replaces_once(self, ws: Workspace) -> None:
        target = ws.root / "src" / "app.py"
        registry_tools = {t.name: t for t in file_tools(ws)}
        out = self._run(
            registry_tools,
            "apply_edit",
            {"path": "src/app.py", "old_string": "return 42", "new_string": "return 43"},
        )
        assert "+    return 43" in out
        assert "return 43" in target.read_text()

    def test_grep_finds_matches_with_lines(self, tools: dict[str, object]) -> None:
        out = self._run(tools, "grep_search", {"pattern": r"return \d+", "glob": "*.py"})
        assert "src/app.py:2" in out

    def test_grep_no_match_message(self, tools: dict[str, object]) -> None:
        out = self._run(tools, "grep_search", {"pattern": "nonexistent-xyz"})
        assert out.startswith("no matches")

    def test_write_file_creates_parents(self, tools: dict[str, object], tmp_path: Path) -> None:
        self._run(tools, "write_file", {"path": "a/b/c.txt", "content": "deep"})
        assert (tmp_path / "a" / "b" / "c.txt").read_text() == "deep"

    def test_registry_end_to_end_includes_validation(self, ws: Workspace) -> None:
        from byoa.tools import ToolRegistry

        registry = ToolRegistry()
        registry.register_all(file_tools(ws))
        bad = registry.execute("read_file", {"wrong": True})
        assert bad.startswith("ERROR: invalid arguments")


class TestEditHardening:
    def test_crlf_file_requires_matching_old_string(self, ws: Workspace) -> None:
        """CRLF files keep \r in content; a \n-only old_string won't match.
        The error tells the model to re-read — never silently corrupts."""
        from byoa.tools import ToolError as TE

        target = ws.root / "win.txt"
        target.write_bytes(b"line1\r\nline2\r\n")
        tools = {t.name: t for t in file_tools(ws)}
        with pytest.raises(TE, match="not found"):
            self._run(tools, "apply_edit", {
                "path": "win.txt", "old_string": "line1\n", "new_string": "one\n",
            })

    def test_crlf_edit_with_exact_match_preserves_newlines(self, ws: Workspace) -> None:
        target = ws.root / "win2.txt"
        target.write_bytes(b"alpha\r\nbeta\r\n")
        registry_tools = {t.name: t for t in file_tools(ws)}
        out = self._run(registry_tools, "apply_edit", {
            "path": "win2.txt",
            "old_string": "alpha\r\n",
            "new_string": "ALPHA\r\n",
        })
        assert b"ALPHA\r\n" in target.read_bytes()
        assert "+ALPHA" in out

    def test_large_file_guard(self, tmp_path: Path) -> None:
        big = tmp_path / "big.txt"
        big.write_text("x" * 300_000)
        small_ws = Workspace(tmp_path)
        tool = apply_edit_tool(small_ws)
        with pytest.raises(ToolError, match="too large to edit"):
            tool.func({
                "path": "big.txt", "old_string": "x", "new_string": "y",
            })

    def test_utf8_content_roundtrips(self, tools: dict[str, object], tmp_path: Path) -> None:
        self._run(tools, "write_file", {"path": "u.md", "content": "# héllo → wörld\n"})
        out = self._run(tools, "read_file", {"path": "u.md"})
        assert "héllo → wörld" in out

    def _run(self, tools: dict[str, object], name: str, args: dict[str, object]) -> str:
        func = tools[name].func
        return str(func(args))


class TestRepoIntrospection:
    def test_symbol_search_finds_python_defs(self, ws: Workspace) -> None:
        (ws.root / "src" / "service.py").write_text(
            "def deploy_service():\n    pass\n\nclass Cache:\n    pass\n"
        )
        tools = {t.name: t for t in file_tools(ws)}
        tools["symbol_search"] = symbol_search_tool(ws)
        out = self._run(tools, "symbol_search", {"query": "deploy"})
        assert "src/service.py:1: def deploy_service" in out

    def test_repo_summary_counts_files(self, ws: Workspace) -> None:
        tools = {t.name: t for t in file_tools(ws)}
        tools["repo_summary"] = repo_summary_tool(ws)
        out = self._run(tools, "repo_summary", {})
        assert ".py" in out and "src/" in out

    def test_vcs_snapshot_reports_changes(self, ws: Workspace) -> None:
        import subprocess

        subprocess.run(["git", "init", "-q"], cwd=ws.root, check=True)
        subprocess.run(["git", "-C", str(ws.root), "add", "."], check=True)
        subprocess.run(
            ["git", "-C", str(ws.root), "-c", "user.email=t@t", "-c", "user.name=t",
             "commit", "-qm", "init"],
            check=True,
        )
        (ws.root / "new.py").write_text("x = 1\n")
        tool = vcs_snapshot_tool(ws)
        out = str(tool.func({}))
        assert "new.py" in out

    def test_vcs_snapshot_softly_reports_non_repo(self, ws: Workspace) -> None:
        tool = vcs_snapshot_tool(ws)
        out = str(tool.func({}))
        assert out == "not a git repository"

    def _run(self, tools: dict[str, object], name: str, args: dict[str, object]) -> str:
        return str(tools[name].func(args))
