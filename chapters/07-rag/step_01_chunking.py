"""Step 1 — Chunking: paragraph-first, overlap on hard splits.

Run: python chapters/07-rag/step_01_chunking.py
"""

from __future__ import annotations

from byoa.retrieval import chunk_text

DOC = """# Deployment Guide

Deployments start from the repository root. The deploy script builds a
release image, pushes it, and flips traffic.

Rollbacks use the same entry point with an explicit revision argument.
Always verify health endpoints after any flip.

Long documents also need chunking. Imagine this paragraph keeps going far
beyond our target size so that the splitter must cut it into overlapping
pieces, carrying context across the boundary like a sliding window would.
""" + (" filler words to pad length " * 20)


def main() -> None:
    chunks = chunk_text("deploy-guide", DOC, size=300, overlap=60)
    print(f"{len(chunks)} chunks:\n")
    for chunk in chunks:
        preview = chunk.text[:70].replace("\n", " ")
        print(f"[{chunk.doc_id}:{chunk.index}] {len(chunk.text):>4} chars | {preview}...")


if __name__ == "__main__":
    main()
