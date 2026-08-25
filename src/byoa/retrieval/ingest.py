"""Ingestion: practical local inputs -> Documents.

Supported today: Markdown (.md), plain text (.txt/.text), HTML
(.html/.htm), and JSON (list of objects with `content`/`text` plus optional
`title`, `id`, or arbitrary metadata fields).

Handled explicitly:
- UTF-8 everywhere; undecodable files are reported, not silently mangled
- empty files produce no documents (with a notice)
- very large files are kept whole (chunking handles size later)
- duplicate content (same sha) is skipped with a recorded reason

PDF is deliberately NOT supported in the base install — it would require a
parsing dependency unrelated to the lesson. See ROADMAP for the optional extra.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

from .documents import Document


@dataclass
class IngestReport:
    documents: list[Document] = field(default_factory=list)
    skipped_duplicates: list[str] = field(default_factory=list)
    skipped_empty: list[str] = field(default_factory=list)
    unsupported: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


class _HTMLTextExtractor(HTMLParser):
    """Stdlib HTML->text. Keeps headings on their own lines for chunking."""

    SKIP = {"script", "style", "head"}
    BLOCK = {
        "p",
        "div",
        "section",
        "article",
        "li",
        "tr",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "br",
    }

    def __init__(self) -> None:
        super().__init__()
        self._parts: list[str] = []
        self._skip_depth = 0
        self._heading_tag: str | None = None
        self.title = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.SKIP:
            self._skip_depth += 1
        elif tag in ("h1", "h2", "h3", "h4"):
            level = int(tag[1])
            self._parts.append("\n" + "#" * level + " ")
            self._heading_tag = tag

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP and self._skip_depth > 0:
            self._skip_depth -= 1
        elif tag == self._heading_tag:
            self._heading_tag = None
            self._parts.append("\n")
        elif tag in self.BLOCK:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        if self._heading_tag is None:
            self._parts.append(data)
        else:
            self._parts.append(data.strip())

    def text(self) -> str:
        raw = "".join(self._parts)
        return re.sub(r"\n{3,}", "\n\n", raw).strip()


def html_to_text(html: str) -> tuple[str, str]:
    """Return (markdown-ish text, <title>)."""
    extractor = _HTMLTextExtractor()
    extractor.feed(html)
    extractor.close()
    title = re.search(r"<title>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    return extractor.text(), (title.group(1).strip() if title else "")


def document_from_path(path: Path) -> Document | None:
    suffix = path.suffix.lower()
    raw = path.read_bytes()

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path.name}: not valid UTF-8 ({exc})") from exc

    if not text.strip():
        return None

    if suffix == ".html" or suffix == ".htm":
        body, title = html_to_text(text)
        return Document.from_text(body, title=title or path.stem, source=str(path))
    if suffix == ".md":
        heading_match = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
        title = heading_match.group(1).strip() if heading_match else path.stem
        return Document.from_text(text, title=title, source=str(path))
    if suffix in (".txt", ".text"):
        first_line = next((ln.strip() for ln in text.splitlines() if ln.strip()), path.stem)
        title = first_line[:80]
        return Document.from_text(text, title=title, source=str(path))

    raise ValueError(f"unsupported extension {suffix!r} for {path.name}")


def documents_from_json(payload: str, *, default_title: str = "json-input") -> list[Document]:
    data = json.loads(payload)
    if isinstance(data, dict):
        data = [data]
    docs: list[Document] = []
    for position, item in enumerate(data):
        if not isinstance(item, dict):
            raise ValueError(f"json item #{position} is not an object")
        content = str(item.get("content") or item.get("text") or "")
        if not content.strip():
            continue
        metadata = {
            key: str(value)
            for key, value in item.items()
            if key not in {"content", "text", "title", "id"}
            and isinstance(value, (str, int, float, bool))
        }
        docs.append(
            Document.from_text(
                content,
                title=str(item.get("title") or f"{default_title}#{position}"),
                source=str(item.get("id") or f"{default_title}:{position}"),
                metadata=metadata,
                doc_id=str(item["id"]) if item.get("id") else None,
            )
        )
    return docs


class Ingestor:
    """Folder/file ingestion with dedup by content hash."""

    SUPPORTED_SUFFIXES = {".md", ".txt", ".text", ".html", ".htm", ".json"}

    def __init__(self) -> None:
        self._seen_hashes: set[str] = set()

    def ingest(self, target: Path) -> IngestReport:
        report = IngestReport()
        paths = (
            [target]
            if target.is_file()
            else sorted(p for p in target.rglob("*") if p.is_file())
        )
        for path in paths:
            if path.suffix.lower() not in self.SUPPORTED_SUFFIXES:
                report.unsupported.append(str(path))
                continue
            try:
                if path.suffix.lower() == ".json":
                    new_docs = documents_from_json(
                        path.read_text(encoding="utf-8"), default_title=path.stem
                    )
                else:
                    doc = document_from_path(path)
                    new_docs = [doc] if doc else []
                    if doc is None:
                        report.skipped_empty.append(str(path))
                        continue
            except (ValueError, json.JSONDecodeError) as exc:
                report.errors.append(f"{path}: {exc}")
                continue

            for doc in new_docs:
                digest = doc.content_hash()
                if digest in self._seen_hashes:
                    report.skipped_duplicates.append(doc.doc_id)
                    continue
                self._seen_hashes.add(digest)
                report.documents.append(doc)
        return report


__all__ = ["IngestReport", "Ingestor", "document_from_path", "documents_from_json", "html_to_text"]
