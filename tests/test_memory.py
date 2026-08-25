from __future__ import annotations

from pathlib import Path

from byoa.memory import (
    MEMORY_FILENAME,
    PersistentMemory,
    ProjectInstructions,
    WorkingMemory,
    memory_tools,
)
from byoa.tools import ToolRegistry


class TestPersistentMemory:
    def test_remember_recall_roundtrip(self, tmp_path: Path) -> None:
        memory = PersistentMemory(tmp_path / MEMORY_FILENAME)
        memory.remember("user/name", "Erbol")
        memory.remember("project/stack", "python 3.12")
        assert memory.recall("user/name") == "Erbol"
        assert memory.keys() == ["default/project/stack", "default/user/name"]

    def test_persists_across_instances(self, tmp_path: Path) -> None:
        path = tmp_path / MEMORY_FILENAME
        PersistentMemory(path).remember("k", "v1")
        second = PersistentMemory(path)
        assert second.recall("k") == "v1"

    def test_update_changes_text_and_timestamp(self, tmp_path: Path) -> None:
        memory = PersistentMemory(tmp_path / MEMORY_FILENAME)
        memory.remember("k", "old")
        first_updated = memory._notes["default/k"].updated_at
        memory.remember("k", "new")
        note = memory._notes["default/k"]
        assert note.text == "new"
        assert note.updated_at >= first_updated

    def test_forget(self, tmp_path: Path) -> None:
        memory = PersistentMemory(tmp_path / MEMORY_FILENAME)
        memory.remember("gone", "soon")
        assert memory.forget("gone") is True
        assert memory.recall("gone") is None
        assert memory.forget("never-there") is False

    def test_search_keyword_overlap_with_recency_boost(self, tmp_path: Path) -> None:
        import time

        memory = PersistentMemory(tmp_path / MEMORY_FILENAME)
        memory.remember("db", "postgres runs on port 5432")
        memory.remember("editor", "neovim config lives in dotfiles")
        time.sleep(0.01)
        memory.remember("db-replica", "replica lag monitored via grafana")

        hits = memory.search("postgres database port")
        assert hits[0][0].key == "db"
        # unrelated notes are not returned
        assert all(h[0].key != "editor" for h in hits)

    def test_search_no_match_returns_empty(self, tmp_path: Path) -> None:
        memory = PersistentMemory(tmp_path / MEMORY_FILENAME)
        memory.remember("a", "apples")
        assert memory.search("quantum physics") == []


class TestWorkingMemory:
    def test_set_get_render_order_stable(self) -> None:
        wm = WorkingMemory()
        wm.set("b", "2")
        wm.set("a", "1")
        wm.set("b", "two")
        assert wm.get("a") == "1" and wm.get("b") == "two"
        rendered = wm.render()
        assert rendered.index("b:") < rendered.index("a:")

    def test_render_limit(self) -> None:
        wm = WorkingMemory()
        wm.set("x", "word " * 1000)
        assert len(wm.render(limit_chars=50)) <= 50


class TestProjectInstructions:
    def test_loads_agents_md(self, tmp_path: Path) -> None:
        (tmp_path / "AGENTS.md").write_text("Always run tests before committing.")
        instructions = ProjectInstructions(tmp_path)
        assert instructions.found
        assert "run tests" in instructions.system_prompt_section()

    def test_missing_file_is_empty_not_error(self, tmp_path: Path) -> None:
        instructions = ProjectInstructions(tmp_path)
        assert not instructions.found
        assert instructions.system_prompt_section() == ""

    def test_explicit_filename_wins(self, tmp_path: Path) -> None:
        (tmp_path / "CUSTOM.md").write_text("custom rules")
        instructions = ProjectInstructions(tmp_path, filename="CUSTOM.md")
        assert "custom rules" in instructions.text


class TestMemoryTools:
    def _registry(self, tmp_path: Path) -> ToolRegistry:
        registry = ToolRegistry()
        registry.register_all(memory_tools(PersistentMemory(tmp_path / MEMORY_FILENAME)))
        return registry

    def test_agent_roundtrip_through_registry(self, tmp_path: Path) -> None:
        registry = self._registry(tmp_path)
        out = registry.execute(
            "remember", {"key": "deploy/host", "text": "staging.example.com"}
        )
        assert "created memory" in out
        recalled = registry.execute("recall", {"key": "deploy/host"})
        assert "[memory] staging.example.com" in recalled
        assert "forgotten" in registry.execute("forget", {"key": "deploy/host"})
        missing = registry.execute("recall", {"key": "deploy/host"})
        assert "no memory" in missing and "Known keys" in missing

    def test_oversized_note_rejected(self, tmp_path: Path) -> None:
        registry = self._registry(tmp_path)
        out = registry.execute("remember", {"key": "big", "text": "x" * 5000})
        assert out.startswith("ERROR:")
