"""Second local retrieval dataset: 24 documents, 34 labeled queries.

Honest label: this is a *local educational retrieval evaluation*, not a
benchmark. Categories covered per query:

- exact-lexical      terms appear verbatim
- paraphrase         same meaning, different words (hard for BM25)
- multi-keyword      answer needs two distinct concepts
- distractor         a near-miss document shares most vocabulary
- answer-absent      no document answers it (expect zero hits)
- boundary-split     the answer straddles a chunking boundary
- metadata-filter    requires filtering by doc metadata
- duplicate-source   two docs contain near-identical text

Structure:
    DOCS: dict[doc_id -> (title, text, metadata)]
    QUERIES: list of (query_id, query, relevant_doc_ids, category)
"""

from __future__ import annotations

from dataclasses import dataclass, field

D = lambda doc_id, title, text, **meta: (doc_id, title, text, meta)  # noqa: E731

DOCS_RAW = [
    D("deploy-staging", "Deploy to staging",
      "Deploy to staging with scripts/deploy.sh staging. The pipeline runs "
      "unit tests before pushing the image. Staging refreshes nightly.",
      env="staging", team="platform"),
    D("deploy-prod", "Deploy to production",
      "Production deploys need two approvals and a green staging run. "
      "Use scripts/deploy.sh production after the release checklist.",
      env="production", team="platform"),
    D("rollback", "Rollbacks",
      "Rollback redeploys the previous image tag: scripts/deploy.sh rollback "
      "production <revision>. Always verify health endpoints after rollback.",
      env="production", team="platform"),
    D("auth-signin", "Sign-in flow",
      "Users sign in with an email link. Sessions last seven days and the "
      "sign-in page redirects to the dashboard afterwards.",
      team="identity"),
    D("auth-tokens", "Session tokens",
      "Session tokens rotate every seven days. Refresh tokens are single-use "
      "and tied to one device.",
      team="identity"),
    D("rate-limits", "API rate limits",
      "The API allows 60 requests per minute per key on the free tier and "
      "600 requests per minute on Pro. Over-quota calls return HTTP 429 with "
      "a Retry-After header.",
      team="api"),
    D("billing-pdf", "Invoices",
      "Invoices are generated on the first day of each month and can be "
      "downloaded as PDFs from the billing portal.",
      team="finance"),
    D("billing-refunds", "Refund policy",
      "Refunds are issued to the original payment method within five "
      "business days of approval.",
      team="finance"),
    D("oncall", "On-call rotation",
      "The primary on-call rotation changes every Monday at 10:00. Sev1 "
      "incidents page the primary immediately.",
      team="sre"),
    D("sev-process", "Incident severities",
      "Sev1 is customer-impacting downtime; Sev2 is degraded performance; "
      "Sev3 is an internal-only issue. Each severity has its own SLA.",
      team="sre"),
    D("db-postgres", "PostgreSQL cluster",
      "The primary PostgreSQL cluster runs on db.internal port 5432 with two "
      "streaming replicas. Failover is automated via Patroni.",
      team="data"),
    D("cache-redis", "Redis cache",
      "Redis caches session lookups with a 15 minute TTL. Cache misses fall "
      "through to Postgres.",
      team="data"),
    D("feature-flags", "Feature flags",
      "Flags live in Unleash. New flags require an expiry date and an owner; "
      "stale flags are removed by a monthly job.",
      team="platform"),
    D("logs", "Log retention",
      "Application logs ship to Loki and are retained for 30 days hot, one "
      "year cold in object storage.",
      team="sre"),
    D("metrics", "Metrics stack",
      "Prometheus scrapes metrics every 30 seconds; dashboards live in "
      "Grafana under the SRE folder.",
      team="sre"),
    D("ci-pipeline", "CI pipeline",
      "GitHub Actions runs lint, type-check, unit tests, and build on every "
      "pull request. The pipeline must finish within 20 minutes.",
      team="platform"),
    D("code-review", "Code review policy",
      "Every pull request needs one approving review and passing CI. Authors "
      "may not approve their own pull requests.",
      team="platform"),
    D("sdks-python", "Python SDK",
      "The Python SDK wraps the REST API with retries and pagination. Install "
      "with pip install acme-sdk.",
      team="api"),
    D("webhooks", "Webhooks",
      "Webhooks deliver JSON POSTs to your endpoint with at-least-once "
      "semantics and exponential backoff for non-2xx responses.",
      team="api"),
    D("gdpr", "GDPR requests",
      "Data deletion requests are fulfilled within 30 days via the privacy "
      "queue; exports use the same queue.",
      team="legal"),
    D("mobile-push", "Mobile push notifications",
      "Push notifications use Firebase Cloud Messaging. Tokens expire when "
      "the app is uninstalled.",
      team="mobile"),
    D("search-ranking", "Search ranking",
      "Site search blends keyword matching with learned relevance weights; "
      "queries are logged for offline evaluation.",
      team="search"),
    D("mirror-a", "Rate limits (mirror)",
      "The API allows 60 requests per minute per key on the free tier and "
      "600 requests per minute on Pro. Over-quota calls return HTTP 429 with "
      "a Retry-After header.",
      team="api"),
    D("boundary-doc", "Quotas and resets",
      "Quota windows reset at the top of each minute. When the reset happens, "
      "in-flight requests still count against the previous window.",
      team="api"),
]

DOCS: dict[str, tuple[str, str, dict[str, str]]] = {
    doc_id: {"title": title, "text": text, "metadata": meta}
    for doc_id, title, text, meta in (
        (d[0], d[1], d[2], d[3]) for d in DOCS_RAW
    )
}


@dataclass
class QueryCase:
    query_id: str
    query: str
    relevant: set[str]
    category: str


QUERIES: list[QueryCase] = [
    QueryCase("q01", "deploy to staging", {"deploy-staging"}, "exact-lexical"),
    QueryCase("q02", "production deployment approvals",
              {"deploy-prod"}, "exact-lexical"),
    QueryCase("q03", "how do I roll back a bad release",
              {"rollback"}, "paraphrase"),
    QueryCase("q04", "sign in with email link", {"auth-signin"}, "exact-lexical"),
    QueryCase("q05", "session lifetime duration", {"auth-tokens"}, "paraphrase"),
    QueryCase("q06", "requests per minute quota", {"rate-limits"}, "exact-lexical"),
    QueryCase("q07", "HTTP 429 too many requests", {"rate-limits", "mirror-a"},
              "multi-keyword"),
    QueryCase("q08", "download monthly invoice pdf", {"billing-pdf"}, "multi-keyword"),
    QueryCase("q09", "refund timeline business days", {"billing-refunds"},
              "exact-lexical"),
    QueryCase("q10", "who gets paged during sev1", {"oncall", "sev-process"},
              "multi-keyword"),
    QueryCase("q11", "postgres failover replicas", {"db-postgres"}, "exact-lexical"),
    QueryCase("q12", "session cache ttl", {"cache-redis"}, "exact-lexical"),
    QueryCase("q13", "flag cleanup policy", {"feature-flags"}, "paraphrase"),
    QueryCase("q14", "log retention loki", {"logs"}, "exact-lexical"),
    QueryCase("q15", "prometheus scrape interval grafana dashboards",
              {"metrics"}, "multi-keyword"),
    QueryCase("q16", "pull request requirements ci", {"ci-pipeline", "code-review"},
              "multi-keyword"),
    QueryCase("q17", "python client library install", {"sdks-python"}, "paraphrase"),
    QueryCase("q18", "webhook retry backoff semantics", {"webhooks"}, "exact-lexical"),
    QueryCase("q19", "gdpr deletion deadline", {"gdpr"}, "exact-lexical"),
    QueryCase("q20", "firebase push token lifecycle", {"mobile-push"}, "exact-lexical"),
    QueryCase("q21", "site search relevance weights", {"search-ranking"},
              "exact-lexical"),
    # distractors: heavy vocabulary overlap with a wrong doc
    QueryCase("q22", "deploy quotas for staging keys", {"boundary-doc"},
              "distractor"),
    QueryCase("q23", "rotate session keys seven days", {"auth-tokens"},
              "distractor"),
    # answer absent
    QueryCase("q24", "kubernetes cluster autoscaling", set(), "answer-absent"),
    QueryCase("q25", "quarterly tax filing deadlines", set(), "answer-absent"),
    QueryCase("q26", "office ping pong tournament rules", set(), "answer-absent"),
    # boundary split: sentence spans chunk boundary in boundary-doc
    QueryCase("q27", "do in-flight requests count against the old window",
              {"boundary-doc"}, "boundary-split"),
    QueryCase("q28", "quota window reset timing", {"boundary-doc"}, "boundary-split"),
    # duplicate source: both mirrors are correct answers
    QueryCase("q29", "free tier limit per key", {"rate-limits", "mirror-a"},
              "duplicate-source"),
    # metadata filter cases (used with filtered indexes)
    QueryCase("q30", "staging environment deploy", {"deploy-staging"}, "metadata-filter"),
    QueryCase("q31", "production deploy checklist", {"deploy-prod"}, "metadata-filter"),
    QueryCase("q32", "identity team sign-in docs", {"auth-signin"}, "metadata-filter"),
    QueryCase("q33", "finance invoices portal", {"billing-pdf"}, "metadata-filter"),
    QueryCase("q34", "api rate limits pro plan", {"rate-limits", "mirror-a"},
              "metadata-filter"),
]


__all__ = ["DOCS", "QUERIES", "QueryCase"]
