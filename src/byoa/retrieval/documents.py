"""Typed document model with full provenance.

Every chunk knows where it came from: document id, character offsets in the
*original* text, the heading it lives under, and arbitrary metadata. Citations
in generated answers resolve through this chain.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field


def new_document_id(content: str, *, prefix: str = "doc") -> str:
    """Stable id derived from content hash (same text -> same id)."""
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}-{digest}"


@dataclass
class Document:
    doc_id: str
    title: str
    content: str
    source: str = ""  # path/URL the content came from
    metadata: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_text(
        cls,
        content: str,
        *,
        title: str | None = None,
        source: str = "",
        metadata: dict[str, str] | None = None,
        doc_id: str | None = None,
    ) -> Document:
        return cls(
            doc_id=doc_id or new_document_id(content),
            title=title or source or "untitled",
            content=content,
            source=source,
            metadata=metadata or {},
        )

    def content_hash(self) -> str:
        return hashlib.sha256(self.content.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Chunk:
    """A retrievable passage with provenance back to its document."""

    doc_id: str
    index: int
    text: str
    start: int = 0  # char offset in the ORIGINAL document content
    end: int = 0  # exclusive; end-start may exceed len(text) when normalized
    heading: str = ""
    metadata: dict[str, str] = field(default_factory=dict)

    @property
    def chunk_id(self) -> str:
        return f"{self.doc_id}:{self.index}"

    def citation_label(self) -> str:
        head = self.heading or self.metadata.get("title", "")
        return f"[{self.chunk_id}{'|' + head if head else ''}]"


__all__ = ["Chunk", "Document", "new_document_id", "uuid"]
