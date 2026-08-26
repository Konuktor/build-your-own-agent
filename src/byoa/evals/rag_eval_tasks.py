"""Retrieval/RAG eval tasks for the suite registry (deterministic, offline)."""

from __future__ import annotations

from byoa.evals.base import (
    TaskResult,  # noqa: E402  (used by custom runners)
    TaskSpec,
)
from byoa.llm import FakeLLM
from byoa.retrieval import (
    BM25Index,
    Document,
    RagConfig,
    RagPipeline,
    hit_rate_at_k,
    mrr,
    ndcg_at_k,
)
from byoa.retrieval.fixtures import CORPUS


def rag_pipeline_task() -> TaskSpec:
    """End-to-end RAG answer with validated citations over the fixture corpus."""

    def build() -> tuple[RagPipeline, list[str]]:
        config = RagConfig(retriever="hybrid", candidate_k=8, final_k=3,
                           char_budget=2500, chunker="headings")
        script = [
            "Rate limits are 60 requests per minute per API key [E1].",
            "Roll back with the same deploy script and an explicit revision [E1].",
            "Insufficient evidence to answer.",
        ]
        pipeline = RagPipeline(FakeLLM(script), config=config)
        docs = [
            Document.from_text(
                "# Public API\n\nRate limits are 60 requests per minute per API key.\n"
                "Exceeding them returns HTTP 429 with Retry-After.\n",
                title="api", source="fixture://api"),
            Document.from_text(
                "# Deployment\n\nDeploy with scripts/deploy.sh staging.\n"
                "## Rollback\n\nUse the same script plus a revision.\n",
                title="deploy", source="fixture://deploy"),
        ]
        pipeline.add_documents(docs)
        valid_ids = [f"E{i + 1}" for i in range(3)]
        return pipeline, valid_ids


    def run_and_check() -> bool:
        pipeline, _ids = build()
        result = pipeline.ask("What are the rate limits?")
        if result.answer.abstained or "[E" not in result.answer.text:
            return False
        rollback = pipeline.ask("how do I roll back?")
        if rollback.answer.abstained:
            return False
        unicorn = pipeline.ask("who won the 2038 world cup?")
        return unicorn.answer.abstained

    class _Adapter(TaskSpec):
        pass

    # Bridge: reuse TaskSpec machinery via a tiny shim task.
    def custom_runner() -> TaskResult:
        from byoa.evals.base import TaskResult

        success = run_and_check()
        return TaskResult(task_name="rag-pipeline-e2e", success=success,
                          turns=3, tool_errors=0, stop_reason="completed",
                          detail="")


    return TaskSpec(
        name="rag-pipeline-e2e",
        prompt="answer three questions",
        script=[],
        custom_runner=custom_runner,
    )


def retrieval_metric_task() -> TaskSpec:
    """Metrics computed on graded qrels must hit known fixture values."""

    from byoa.tools import ToolRegistry

    def custom_runner() -> TaskResult:
        from byoa.evals.base import TaskResult

        try:
            index = BM25Index()
            from byoa.retrieval.chunking import chunk_text

            for doc_id, text in CORPUS.items():
                for chunk in chunk_text(doc_id, text)[
                    :1
                ]:
                    index.add_chunk(chunk)
            ranked = [h.chunk.chunk_id for h in index.search("deploy staging", k=4)]
            relevant = {"deploy:0"}
            mrr_value = mrr([ranked], [relevant])
            hit = hit_rate_at_k(ranked, relevant, k=2)
            ndcg_value = ndcg_at_k(ranked, {"deploy:0": 3.0}, k=4)
            ok = hit == 1.0 and mrr_value > 0.5 and ndcg_value > 0.0
            detail = f"mrr={mrr_value:.2f} hit={hit} ndcg={ndcg_value:.2f}"
        except Exception as exc:  # noqa: BLE001
            return TaskResult("retrieval-metrics-fixture", False, 1, 0, "error",
                              f"{type(exc).__name__}: {exc}")
        return TaskResult("retrieval-metrics-fixture", bool(ok), 1, 0, "completed", detail)

    return TaskSpec(
        name="retrieval-metrics-fixture",
        prompt="compute metrics",
        script=[],
        tools=lambda root: ToolRegistry(),
        custom_runner=custom_runner,
    )
