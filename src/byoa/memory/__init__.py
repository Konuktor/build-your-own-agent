"""Persistent memory for agents: a plain JSON file, deliberately simple.

Layers covered in Chapter 06:

- conversation history  -> handled by the agent loop / context manager
- working memory        -> :class:`WorkingMemory`
- project instructions  -> :class:`ProjectInstructions` (AGENTS.md-style)
- persistent memory     -> :class:`PersistentMemory` (key/value notes on disk)

No vector database. Retrieval here is keyword overlap with a recency boost;
Chapter 07 replaces it with real ranking.
"""

from __future__ import annotations

import json
import math
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from byoa.tools import Tool, ToolError

MEMORY_FILENAME = "memory.json"


@dataclass
class MemoryNote:
    key: str
    text: str
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9_]+", text.lower()))


class PersistentMemory:
    """Key/value notes stored in one JSON file.

    Deliberate limitations (teaching points): no embeddings, no concurrency
    control, whole-file rewrite on save. Good enough for one agent on one
    machine — and trivially inspectable.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self._notes: dict[str, MemoryNote] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        for item in raw.get("notes", []):
            note = MemoryNote(**item)
            self._notes[note.key] = note

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"notes": [asdict(n) for n in self._notes.values()]}
        self.path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def remember(self, key: str, text: str) -> None:
        now = time.time()
        existing = self._notes.get(key)
        if existing:
            existing.text = text
            existing.updated_at = now
        else:
            self._notes[key] = MemoryNote(key=key, text=text, created_at=now, updated_at=now)
        self.save()

    def recall(self, key: str) -> str | None:
        note = self._notes.get(key)
        return note.text if note else None

    def forget(self, key: str) -> bool:
        if key in self._notes:
            del self._notes[key]
            self.save()
            return True
        return False

    def keys(self) -> list[str]:
        return sorted(self._notes)

    def search(self, query: str, *, limit: int = 5) -> list[tuple[MemoryNote, float]]:
        """Keyword-overlap scoring with recency boost. Deterministic."""
        query_terms = _tokenize(query)
        if not query_terms:
            return []
        scored: list[tuple[MemoryNote, float]] = []
        now = time.time()
        for note in self._notes.values():
            note_terms = _tokenize(note.key + " " + note.text)
            overlap = len(query_terms & note_terms)
            if overlap == 0:
                continue
            age_days = max((now - note.updated_at) / 86_400, 0)
            recency_boost = 1.0 / (1.0 + math.log1p(age_days))
            scored.append((note, overlap + recency_boost))
        scored.sort(key=lambda pair: (-pair[1], pair[0].key))
        return scored[:limit]


class WorkingMemory:
    """Scratchpad facts for the current session (not persisted)."""

    def __init__(self) -> None:
        self._facts: dict[str, str] = {}
        self._order: list[str] = []

    def set(self, key: str, value: str) -> None:
        if key not in self._facts:
            self._order.append(key)
        self._facts[key] = value

    def get(self, key: str) -> str | None:
        return self._facts.get(key)

    def render(self, *, limit_chars: int = 2000) -> str:
        lines = [f"{k}: {self._facts[k]}" for k in self._order]
        out = "\n".join(lines)
        return out[:limit_chars]


class ProjectInstructions:
    """Loads an AGENTS.md-style instructions file into the system prompt."""

    DEFAULT_FILES = ("AGENTS.md", "CLAUDE.md", ".byoa-instructions.md")

    def __init__(self, root: Path, filename: str | None = None) -> None:
        candidates = [filename] if filename else list(self.DEFAULT_FILES)
        self.text = ""
        for name in candidates:
            candidate = root / name
            if candidate.is_file():
                self.text = candidate.read_text(encoding="utf-8")
                break

    @property
    def found(self) -> bool:
        return bool(self.text.strip())

    def system_prompt_section(self) -> str:
        if not self.found:
            return ""
        return f"Project instructions:\n{self.text.strip()}"


def memory_tools(memory: PersistentMemory) -> list[Tool]:
    """remember/recall/forget tools to give an agent persistent memory."""

    def remember(args: dict[str, object]) -> str:
        key, text = str(args["key"]), str(args["text"])
        if len(text) > 4000:
            raise ToolError("memory text too long; keep notes under 4000 characters")
        memory.remember(key, text)
        return f"remembered {key!r}"

    def recall(args: dict[str, object]) -> str:
        key = str(args["key"])
        value = memory.recall(key)
        if value is None:
            known = ", ".join(memory.keys()) or "(none)"
            return f"no memory for {key!r}. Known keys: {known}"
        return value

    def forget(args: dict[str, object]) -> str:
        removed = memory.forget(str(args["key"]))
        return "forgotten" if removed else f"no memory named {args['key']!r}"

    return [
        Tool(
            name="remember",
            description="Persist a fact under `key` so future sessions can recall it.",
            parameters={
                "type": "object",
                "properties": {
                    "key": {"type": "string"},
                    "text": {"type": "string"},
                },
                "required": ["key", "text"],
                "additionalProperties": False,
            },
            func=remember,
        ),
        Tool(
            name="recall",
            description="Recall a persisted fact by exact `key`.",
            parameters={
                "type": "object",
                "properties": {"key": {"type": "string"}},
                "required": ["key"],
                "additionalProperties": False,
            },
            func=recall,
        ),
        Tool(
            name="forget",
            description="Delete a persisted fact by `key`.",
            parameters={
                "type": "object",
                "properties": {"key": {"type": "string"}},
                "required": ["key"],
                "additionalProperties": False,
            },
            func=forget,
        ),
    ]


__all__ = [
    "MEMORY_FILENAME",
    "MemoryNote",
    "PersistentMemory",
    "ProjectInstructions",
    "WorkingMemory",
    "memory_tools",
]
