from __future__ import annotations

from pathlib import Path

import pytest

from byoa.tools import Workspace, file_tools
from byoa.tools.base import ToolError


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
