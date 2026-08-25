"""Text chunking for indexing.

Strategies, in teaching progression:

- ``chunk_text``            paragraph-aware merge + hard split with overlap
- ``chunk_by_headings``     Markdown heading boundaries; chunks carry their
                            nearest heading (heading context aids retrieval)
- ``chunk_recursive``       generic separator cascade ("\\n\\n" -> "\\n" -> ". " -> " ")

Every chunk preserves: document id, chunk index, character offsets in the
ORIGINAL content, nearest heading, and metadata.

Failure gallery (see chapter 07): a fixed-size splitter cuts the answer
"ORBIT-7 code rotates on Mondays" in half; tiny chunks destroy local context;
huge chunks dilute ranking.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$", re.MULTILINE)


@dataclass(frozen=True)
class Chunk:
    doc_id: str
    index: int
    text: str
    start: int = 0
    end: int = 0
    heading: str = ""
    metadata: dict[str, str] = field(default_factory=dict)

    @property
    def chunk_id(self) -> str:
        return f"{self.doc_id}:{self.index}"

    def citation_label(self) -> str:
        head = self.heading or self.metadata.get("title", "")
        return f"[{self.chunk_id}{'|' + head if head else ''}]"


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


def _merge_paragraphs(
    paragraphs: list[tuple[int, str]], *, size: int
) -> list[tuple[int, str]]:
    """Merge paragraph (offset, text) pairs while they fit `size`."""
    merged: list[tuple[int, str]] = []
    current_offset = -1
    current_text = ""
    for offset, paragraph in paragraphs:
        if current_text and len(current_text) + len(paragraph) + 2 > size:
            merged.append((current_offset, current_text))
            current_text = paragraph
            current_offset = offset
            continue
        if not current_text:
            current_text, current_offset = paragraph, offset
        else:
            current_text += "\n\n" + paragraph
    if current_text:
        merged.append((current_offset, current_text))
    return merged


def chunk_text(
    doc_id: str,
    text: str,
    *,
    size: int = 800,
    overlap: int = 100,
    metadata: dict[str, str] | None = None,
) -> list[Chunk]:
    """Paragraph-aware chunking with hard-split overlap fallback."""
    if size <= overlap:
        raise ValueError("chunk size must be greater than overlap")

    normalized = text.replace("\r\n", "\n")
    paragraphs: list[tuple[int, str]] = []
    cursor = 0
    for part in normalized.split("\n\n"):
        offset = normalized.find(part[:40], cursor)
        start = offset if offset >= 0 else cursor
        stripped = part.strip()
        if stripped:
            paragraphs.append((start, stripped))
        cursor = start + len(part)

    pieces: list[tuple[int, str]] = []
    for offset, paragraph in paragraphs:
        if len(paragraph) > size:
            step = size - overlap
            piece_start = offset
            position = 0
            while position < len(paragraph):
                piece = paragraph[position : position + size]
                if piece.strip():
                    pieces.append((piece_start + position, piece))
                position += step
                piece_start = offset
        else:
            pieces.append((offset, paragraph))

    merged = _merge_paragraphs(pieces, size=size)

    # Second pass: merged groups may still exceed size when a single huge
    # paragraph was already split — split those again.
    final: list[Chunk] = []
    buffer_text = ""
    buffer_start = 0
    for offset, piece in merged:
        candidate = f"{buffer_text}\n\n{piece}".strip() if buffer_text else piece
        if len(candidate) > size and buffer_text:
            final.append(Chunk(doc_id=doc_id, index=len(final), text=buffer_text,
                               start=buffer_start, end=buffer_start + len(buffer_text),
                               metadata=metadata or {}))
            buffer_text, buffer_start = piece, offset
        else:
            if not buffer_text:
                buffer_start = offset
            buffer_text = candidate
    if buffer_text:
        final.append(Chunk(doc_id=doc_id, index=len(final), text=buffer_text,
                           start=buffer_start, end=buffer_start + len(buffer_text),
                           metadata=metadata or {}))

    # Overlap enrichment: append tail of previous chunk's text where a hard
    # split happened (kept simple: only within same huge-paragraph runs).
    enriched: list[Chunk] = []
    for i, chunk in enumerate(final):
        if i > 0 and chunk.start == final[i - 1].start + len(final[i - 1].text):
            prev_tail = final[i - 1].text[-overlap:] if overlap else ""
            if prev_tail and not chunk.text.startswith(prev_tail):
                chunk = Chunk(
                    doc_id=chunk.doc_id,
                    index=chunk.index,
                    text=prev_tail + chunk.text,
                    start=max(chunk.start - len(prev_tail), 0),
                    end=chunk.end,
                    heading=chunk.heading,
                    metadata=chunk.metadata,
                )
        enriched.append(chunk)
    return [Chunk(doc_id=c.doc_id, index=i, text=c.text, start=c.start, end=c.end,
                  heading=c.heading, metadata=c.metadata)
            for i, c in enumerate(enriched)]


def chunk_by_headings(
    doc_id: str,
    text: str,
    *,
    max_size: int = 1200,
    metadata: dict[str, str] | None = None,
) -> list[Chunk]:
    """Split on Markdown headings; each chunk records its nearest heading."""
    normalized = text.replace("\r\n", "\n")
    matches = list(_HEADING_RE.finditer(normalized))
    sections: list[tuple[str, int, int]] = []

    if not matches:
        return chunk_text(doc_id, normalized, size=max_size, overlap=max_size // 8,
                          metadata={"heading": ""} | (metadata or {}))

    preamble_end = matches[0].start()
    if normalized[:preamble_end].strip():
        sections.append(("", 0, preamble_end))

    for i, match in enumerate(matches):
        start = match.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(normalized)
        sections.append((match.group(2).strip(), start, end))

    chunks: list[Chunk] = []
    for heading, start, end in sections:
        body = normalized[start:end].strip()
        if not body:
            continue
        if len(body) <= max_size:
            chunks.append(Chunk(doc_id=doc_id, index=len(chunks), text=body,
                                start=start, end=start + len(body), heading=heading,
                                metadata=metadata or {}))
        else:
            sub_chunks = chunk_text(doc_id, body, size=max_size, overlap=max_size // 8)
            for sub in sub_chunks:
                chunks.append(Chunk(doc_id=doc_id, index=len(chunks), text=sub.text,
                                    start=start + sub.start, end=start + sub.end,
                                    heading=heading, metadata=metadata or {}))
    return chunks


_SEPARATORS = ["\n\n", "\n", ". ", " "]


def chunk_recursive(
    doc_id: str,
    text: str,
    *,
    size: int = 600,
    separators: list[str] | None = None,
    metadata: dict[str, str] | None = None,
) -> list[Chunk]:
    """Generic recursive splitting along a separator cascade."""
    seps = separators if separators is not None else _SEPARATORS
    normalized = text.replace("\r\n", "\n")

    def recurse(segment: str, offset: int, active_seps: list[str]) -> list[Chunk]:
        if len(segment) <= size:
            stripped = segment.strip()
            if not stripped:
                return []
            return [Chunk(doc_id=doc_id, index=0, text=stripped,
                          start=offset, end=offset + len(segment), metadata=metadata or {})]
        if not active_seps:
            # hard split as last resort
            out: list[Chunk] = []
            step = size
            pos = 0
            while pos < len(segment):
                piece = segment[pos : pos + size]
                if piece.strip():
                    out.extend(recurse(piece, offset + pos, []))
                pos += step
            return out
        sep, rest = active_seps[0], active_seps[1:]
        parts = segment.split(sep)
        chunks: list[Chunk] = []
        buffer = ""
        buffer_offset = offset
        consumed = 0
        for part in parts:
            candidate = buffer + sep + part if buffer else part
            if len(candidate) > size and buffer:
                chunks.extend(recurse(buffer, buffer_offset, rest))
                buffer, buffer_offset = part, offset + consumed + len(sep)
            else:
                if not buffer:
                    buffer_offset = offset + consumed
                buffer = candidate
            consumed += len(part) + len(sep)
        if buffer.strip():
            chunks.extend(recurse(buffer, buffer_offset, rest))
        # re-index
        return [
            Chunk(doc_id=doc_id, index=i, text=c.text, start=c.start, end=c.end,
                  metadata=c.metadata)
            for i, c in enumerate(chunks)
        ]

    return recurse(normalized, 0, seps)


def chunk_documents(
    docs: dict[str, str],
    *,
    size: int = 800,
    overlap: int = 100,
) -> list[Chunk]:
    """Back-compat helper: plain dict -> chunks."""
    chunks: list[Chunk] = []
    for doc_id, text in docs.items():
        chunks.extend(chunk_text(doc_id, text, size=size, overlap=overlap))
    return chunks
