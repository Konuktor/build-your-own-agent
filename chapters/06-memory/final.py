"""Chapter 06 final — persistence across *processes*.

Run: python chapters/06-memory/final.py

Subprocess A remembers a fact; subprocess B (a brand-new interpreter with a
brand-new PersistentMemory instance) recalls it from disk. That's what
"persistent" means.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

WRITER = (
    "import sys\nfrom byoa.memory import PersistentMemory, MEMORY_FILENAME\n"
    "from pathlib import Path\n"
    "m = PersistentMemory(Path(sys.argv[1]) / MEMORY_FILENAME)\n"
    "m.remember('project/secret', 'the deploy key lives in vault/agent')\n"
    "print('A remembered:', m.recall('project/secret'))\n"
)

READER = (
    "import sys\nfrom byoa.memory import PersistentMemory, MEMORY_FILENAME\n"
    "from pathlib import Path\n"
    "m = PersistentMemory(Path(sys.argv[1]) / MEMORY_FILENAME)\n"
    "print('B recalls:', m.recall('project/secret'))\n"
    "print('B search:', [n.key for n, _ in m.search('deploy key vault')])\n"
)


def run_snippet(code: str, memory_dir: str) -> str:
    result = subprocess.run(
        [sys.executable, "-c", code, memory_dir],
        capture_output=True,
        text=True,
        env={
            "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src"),
            "PATH": os.environ["PATH"],
        },
        check=True,
    )
    return result.stdout.strip()


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        print(run_snippet(WRITER, tmp))
        print(run_snippet(READER, tmp))
        print("\nTwo processes, one memory.json — no database involved.")


if __name__ == "__main__":
    main()
