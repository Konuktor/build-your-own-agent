"""Chapter 00 final — the `byoa-chat` CLI lives in src/byoa/cli/chat.py.

This wrapper exists so readers can run the finished artifact from the
chapter directory:

    python chapters/00-first-llm/final_chat.py --demo
    python chapters/00-first-llm/final_chat.py            # real provider
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.argv[0] = "byoa-chat"
if "--demo" in sys.argv:
    sys.argv[sys.argv.index("--demo")] = "--scripted"

from byoa.cli.chat import main  # noqa: E402

if __name__ == "__main__":
    _ = Path(__file__).parent  # noqa: F841 - keep chapter-relative context obvious
    main()
