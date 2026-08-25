"""Step 2 — Persistent memory: a JSON file you can read and grep.

Run: python chapters/06-memory/step_02_persistent_store.py
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from byoa.memory import MEMORY_FILENAME, PersistentMemory


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / MEMORY_FILENAME

        memory = PersistentMemory(path)
        memory.remember("user/preference", "prefers concise answers")
        memory.remember("project/db", "postgres on port 5432")
        memory.remember("project/deploy", "scripts/deploy.sh staging")

        print(json_show(path))

        print("\nsearch 'database port':")
        for note, score in memory.search("database port"):
            print(f"  {score:.2f}  {note.key}: {note.text}")

        print("\nrecall miss is informative:")
        print(" ", memory.recall("nope") or "(None)")

        memory.forget("project/deploy")
        print("keys after forget:", memory.keys())
        print("\nfile on disk is plain JSON:")
        print(json_show(path))


def json_show(path: Path) -> str:
    return f"--- {path.name} ---\n{path.read_text()}"


if __name__ == "__main__":
    main()
