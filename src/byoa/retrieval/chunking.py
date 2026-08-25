"""Text chunking for indexing.

Real corpora are longer than any context window, and ranking works better on
paragraph-sized passages than whole documents. We split paragraph-first,
then hard-split anything still over ``size`` characters with overlap so
ideas that straddle a boundary stay findable.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Chunk:
    doc_id: str
    index: int
    text: str


def _hard_split(text: str, size: int, overlap: int) -> list[str]:
    pieces: list[str] = []
    start = 0
    step = max(size - overlap, 1)
    while start < len(text):
        piece = text[start : start + size].strip()
        if piece:
            pieces.append(piece)
        start += step
    return pieces


def chunk_text(
    doc_id: str,
    text: str,
    *,
    size: int = 800,
    overlap: int = 100,
) -> list[Chunk]:
    """Split ``text`` into paragraph-aware chunks of ~``size`` chars.

    Paragraphs are merged while they fit; a single oversized paragraph is
    hard-split with ``overlap`` characters carried between pieces.
    """
    if size <= overlap:
        raise ValueError("chunk size must be greater than overlap")

    paragraphs = [p.strip() for p in rejoin_paragraphs(text)]
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if len(paragraph) > size:
            if current:
                chunks.append(current.strip())
                current = ""
            chunks.extend(_hard_split(paragraph, size, overlap))
            continue
        candidate = f"{current}\n\n{paragraph}".strip() if current else paragraph
        if len(candidate) > size and current:
            chunks.append(current.strip())
            current = paragraph
        else:
            current = candidate
    if current.strip():
        chunks.append(current.strip())

    return [Chunk(doc_id=doc_id, index=i, text=part) for i, part in enumerate(chunks)]


def rejoin_paragraphs(text: str) -> list[str]:
    """Split on blank lines, normalizing other whitespace inside paragraphs."""
    normalized = text.replace("\r\n", "\n")
    return [p for p in normalized.split("\n\n") if p.strip()]


def chunk_documents(
    docs: dict[str, str],
    *,
    size: int = 800,
    overlap: int = 100,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for doc_id, text in docs.items():
        chunks.extend(chunk_text(doc_id, text, size=size, overlap=overlap))
    return chunks
