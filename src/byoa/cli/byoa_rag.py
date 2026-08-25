"""byoa-rag: local retrieval CLI over a directory of documents.

    byoa-rag ingest ./docs                 # build .byoa-rag-index.json
    byoa-rag search "question"             # ranked chunks with citations
    byoa-rag ask "question"                # grounded answer (FakeLLM offline,
                                           # real provider when BYOA_* is set
                                           # and --live passed)
    byoa-rag eval                          # run the fixture metric suite

The index file stores chunks + vectors; embeddings come from the
deterministic hashing embedder unless --live embeds via a provider.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

INDEX_NAME = ".byoa-rag-index.json"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="byoa-rag", description=__doc__)
    parser.add_argument("--index-dir", type=Path, default=Path("."), help="where the index lives")
    sub = parser.add_subparsers(dest="command", required=True)

    ingest = sub.add_parser("ingest", help="ingest a file or folder")
    ingest.add_argument("target", type=Path)

    search = sub.add_parser("search", help="rank chunks for a query")
    search.add_argument("query")
    search.add_argument("-k", type=int, default=5)

    ask = sub.add_parser("ask", help="grounded answer over ingested documents")
    ask.add_argument("question")
    ask.add_argument("--live", action="store_true", help="use configured provider")

    sub.add_parser("eval", help="run the deterministic metric suite")
    return parser


if TYPE_CHECKING:  # pragma: no cover
    from byoa.retrieval import EmbeddingIndex


def _load_or_empty(
    index_dir: Path, dim: int = 512
) -> tuple[EmbeddingIndex, Path]:
    from byoa.retrieval import EmbeddingIndex, HashingEmbedder

    path = index_dir / INDEX_NAME
    embedder = HashingEmbedder(dim=dim)
    if path.exists():
        return EmbeddingIndex.load(path, embedder=embedder), path
    return EmbeddingIndex(embedder=embedder), path


def cmd_ingest(args: argparse.Namespace) -> int:
    from byoa.retrieval import Ingestor

    index, path = _load_or_empty(args.index_dir)
    report = Ingestor().ingest(args.target)
    if report.errors:
        print("ERRORS:", *report.errors, sep="\n  ", file=sys.stderr)
        return 1
    # Reuse existing chunk text from a prior ingest? Simplest correct model:
    # the index owns chunks; ingest adds new docs' chunks.
    added = 0
    for doc in report.documents:
        from byoa.retrieval.chunking import chunk_by_headings

        chunks = chunk_by_headings(doc.doc_id, doc.content, metadata={"title": doc.title})
        index.add_chunks(chunks)
        added += len(chunks)
    index.save(path)
    print(
        f"ingested {len(report.documents)} docs -> {added} chunks "
        f"(dupes skipped: {len(report.skipped_duplicates)}, "
        f"empty: {len(report.skipped_empty)}, unsupported: {len(report.unsupported)})"
    )
    print(f"index: {path}")
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    index, path = _load_or_empty(args.index_dir)
    if len(index) == 0:
        print(f"empty index ({path}); run 'byoa-rag ingest <folder>' first", file=sys.stderr)
        return 1
    hits = index.search(args.query, k=args.k)
    if not hits:
        print("(no matches)")
        return 0
    for hit in hits:
        print(f"{hit.score:>7.4f}  {hit.chunk.citation_label()}  {hit.chunk.text[:110]!r}")
    return 0


def cmd_ask(args: argparse.Namespace) -> int:
    from byoa.retrieval import GroundedAnswerer, pack_context

    index, _path = _load_or_empty(args.index_dir)
    if len(index) == 0:
        print("empty index; run 'byoa-rag ingest <folder>' first", file=sys.stderr)
        return 1

    hits = index.search(args.question, k=8)
    packed = pack_context(hits, char_budget=3500)

    llm: object
    if args.live:
        from byoa.config import load_settings
        from byoa.llm import OpenAICompatLLM

        llm = OpenAICompatLLM(load_settings())
    else:
        from byoa.llm import FakeLLM

        evidence_ids = ", ".join(e.evidence_id for e in packed.evidence)
        llm = FakeLLM([
            f"[offline scripted answer] Based on evidence {evidence_ids}: "
            "(run with --live and configured BYOA_* variables for a real answer)"
        ])

    grounded_llm: Any = llm
    answer = GroundedAnswerer(grounded_llm).answer(args.question, packed)
    if answer.abstained:
        print(answer.text)
        return 2
    print(answer.text)
    if answer.invalid_citations_stripped:
        print(f"stripped invalid citations: {answer.invalid_citations_stripped}", file=sys.stderr)
    print("\nevidence used:", ", ".join(
        f"{e.evidence_id}={e.chunk.citation_label()}" for e in packed.evidence
    ))
    return 0


def cmd_eval(_args: argparse.Namespace) -> int:
    import subprocess

    script = Path(__file__).resolve().parents[2] / "scripts" / "run_rag_eval.py"
    result = subprocess.run([sys.executable, str(script)])
    return result.returncode


def main() -> None:
    args: argparse.Namespace = _build_parser().parse_args()
    handlers = {
        "ingest": cmd_ingest,
        "search": cmd_search,
        "ask": cmd_ask,
        "eval": cmd_eval,
    }
    raise SystemExit(handlers[args.command](args))


if __name__ == "__main__":
    main()
