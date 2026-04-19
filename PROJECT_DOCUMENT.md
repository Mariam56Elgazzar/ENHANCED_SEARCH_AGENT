# DATA2DASH — Enhanced Hybrid Search Agent

**Project document** — architecture, configuration, data models, retrieval, ranking, UI, testing, and operations.

---

## 1. Purpose and product summary

**DATA2DASH** (configured as `APP_NAME` in `app/core/config.py`) is a research-oriented application that:

- Accepts a natural-language **academic search query**.
- **Expands** the query with generic structural analysis, automated **topic profile** inference (landmarks, exclusions, bundles), and optional **Groq LLM** enrichment.
- **Retrieves** papers using a staged fetching approach from **arXiv** and **OpenAlex** (Semantic Scholar was removed from the live hybrid pipeline due to reliability concerns).
- **Deduplicates** and **merges** records across sources while preserving **source ancestry** (comma-joined `source`, `retrieval_path`).
- **Scores and ranks** candidates using lexical/topic signals plus recency, citations, seminal title boosts, and source confidence.
- Surfaces results in a **Streamlit** workspace (**Search**, **Insights**, **Chat**) with **result accounting** so UI counts are not confused with full corpus totals.

This document serves as the single source of truth for the system architecture, design decisions, and current implementation state of the project.

---

## 2. Technology stack

| Layer | Technology |
|--------|------------|
| Language | Python 3.11+ (CI and local use include 3.13) |
| UI | Streamlit multipage app in `app/frontend/app.py` (Plotly, embedded theme CSS) |
| HTTP / APIs | `requests`, official `arxiv` Python client |
| LLM | LangChain + **langchain-groq** (query expansion, analytics insight text, chat) |
| Config | `python-dotenv`, frozen `Settings` dataclass in `app/core/config.py` |
| Optional API surface | FastAPI / Uvicorn listed in `requirements.txt` (not the primary Streamlit path) |

Dependencies are listed in `requirements.txt`.

---

## 3. Repository layout

```
Enhanced_search_agent/
├── app/
│   ├── __init__.py                 # Package marker (fixes imports / Streamlit)
│   ├── core/
│   │   ├── config.py               # Frozen Settings: env vars, caps, rerank toggles
│   │   └── ranking_weights.py    # Learnable composite weights (optional JSON)
│   ├── evaluation/
│   │   └── metrics.py              # Offline ranking / retrieval metrics helpers
│   ├── schemas/
│   │   ├── paper.py                # Paper dataclass
│   │   └── analytics.py            # AnalyticsSummary dataclass
│   ├── services/
│   │   ├── search_agent.py         # Orchestration: PRF, expand×2, hybrid, rank, paginate
│   │   ├── query_expander.py       # Structural + optional Groq LLM expansion
│   │   ├── query_intent.py         # Lightweight intent hints for ranking
│   │   ├── hybrid_search_service.py  # Staged arXiv/OpenAlex retrieval, dedup, filter, accounting
│   │   ├── arxiv_service.py        # arXiv client, throttle, backoff, LRU + disk cache
│   │   ├── openalex_service.py     # OpenAlex /works, page + cursor paging, caches
│   │   ├── landmark_title_match.py # Canonical vs derivative landmark title strength
│   │   ├── deduplication.py        # Cross-source dedupe and merge
│   │   ├── ranking_service.py    # Composite ranking, optional hybrid/TF–IDF rerank
│   │   ├── hybrid_reranker.py      # BM25 + embedding fusion (optional)
│   │   ├── embedding_service.py    # Sentence-transformer encode + LRU
│   │   ├── analytics_service.py    # Aggregations for Insights
│   │   ├── local_landmarks.py      # Offline landmark injection (fallback)
│   │   └── semantic_service.py     # Legacy helper; not on main hybrid path
│   └── frontend/
│       └── app.py                  # Streamlit multipage: Home, Search, Insights, Chat
├── tests/
│   ├── conftest.py
│   ├── unit/                       # pytest per module (hybrid, ranker, expander, …)
│   └── coverage/
│       ├── ground_truth.py
│       └── test_topic_coverage.py  # Live API recall / MRR (optional, rate-limit sensitive)
├── .cache/
│   ├── arxiv_cache.json
│   ├── openalex_cache.json
│   └── openalex_failures.json
├── requirements.txt
├── ADJUSTMENT_PLAN.md              # Iteration notes (optional)
└── PROJECT_DOCUMENT.md             # This file
```

---

## 4. Environment configuration

Create a **`.env`** file in the project root. Variables consumed by `app/core/config.py`:

| Variable | Role |
|----------|------|
| `GROQ_API_KEY` | **Required** at startup (`settings.validate()`). Powers query expansion and LLM features. |
| `SEMANTIC_SCHOLAR_API_KEY` | Present in settings; hybrid search does not depend on it for the main pipeline. |
| `OPENALEX_MAILTO` | **Strongly recommended** for OpenAlex [polite pool](https://docs.openalex.org/how-to-use-the-api/rate-limits-and-authentication#the-polite-pool): your contact email as query parameter. |
| `APP_ENV` | Default `development`. |
| `CHAT_MODEL` | Default `llama-3.3-70b-versatile`. |
| `FAST_MODEL` | Default `llama-3.1-8b-instant`. |
| `DEFAULT_PAGE_SIZE` | Default **`25`** — Streamlit Search page initial “per page” (user can pick 10 / 20 / 50 / 100). |
| `MAX_RESULTS` | Default **`0`** — no post-ranking slice; set `> 0` only if you need a hard cap on the ranked list. |
| `RETRIEVAL_SOFT_CAP` | Default **`6000`** — safety ceiling on raw rows (staged + progressive). |
| `ENABLE_PROGRESSIVE_SOURCE_FETCH` | Default **`true`** — multi-page arXiv + cursor OpenAlex on the primary query until caps. |
| `ARXIV_PROGRESSIVE_MAX_TOTAL` / `OPENALEX_PROGRESSIVE_MAX_TOTAL` | Defaults **`1200`** / **`3000`** — progressive pass ceilings per provider. |
| `ARXIV_PROGRESSIVE_PAGE_SIZE`, `ARXIV_PROGRESSIVE_MAX_PAGES` | arXiv paging (defaults **50**, **40**). |
| `OPENALEX_PROGRESSIVE_PER_PAGE`, `OPENALEX_PROGRESSIVE_MAX_PAGES` | OpenAlex cursor paging (defaults **200**, **30**). |
| `ARXIV_PER_QUERY_CAP` / `OPENALEX_PER_QUERY_CAP` | Per-variant per-call caps in hybrid Stage 1–3 (defaults **75** / **150**). |
| `FAN_OUT_ALL_VARIANTS` | Default **`false`** — Stage 1 stays close to the **user’s literal query** (arXiv-style); set **`true`** to allow more LLM query variants in Stage 1. |
| `ARXIV_SEARCH_SORT_BY` | **`relevance`** \| **`submittedDate`** \| **`lastUpdatedDate`** — passed to the official `arxiv` client for all hybrid arXiv fetches (including progressive). |
| `ARXIV_DISK_CACHE_TTL_SECONDS` | Default **`3600`** — arXiv **disk** cache TTL (seconds); fresher than global `DISK_CACHE_TTL_SECONDS` for catalog updates. |
| `HYBRID_FILTER_MIN_SEMANTIC` / `HYBRID_FILTER_MIN_TOPIC` | Post-scoring gate (defaults **0.06** / **0.06**). |
| `RERANK_POOL_SIZE` | Default **`1200`** — TF–IDF rerank pool cap (must be ≥ `HYBRID_RERANK_TOP_N` when hybrid rerank is enabled). |
| `TREND_DAYS` | Default **`30`**. |

**Hybrid BM25 + embedding rerank** (optional; default off):

| Variable | Role |
|----------|------|
| `ENABLE_HYBRID_RERANK` | `true` / `false` — rerank top-N with Okapi BM25 + sentence embeddings. |
| `EMBEDDING_MODEL_NAME` | e.g. `sentence-transformers/all-MiniLM-L6-v2`. |
| `HYBRID_RERANK_TOP_N` | Max candidates to score with BM25+embedding (default **`300`**). |
| `HYBRID_RERANK_BM25_WEIGHT` / `HYBRID_RERANK_EMBEDDING_WEIGHT` | Fusion weights (renormalized to sum 1). |
| `HYBRID_RERANK_COMPOSITE_BLEND` | How much fused hybrid score pulls the final composite in the pool (default `0.28`). |
| `HYBRID_EMBEDDING_CACHE_MAX` | LRU cache entries for embedding vectors. |

Implementation: `app/services/hybrid_reranker.py` (BM25 + fusion), `app/services/embedding_service.py` (lazy `sentence-transformers` load + cache). Runs inside `RankingService.rank_papers` after the base composite score; **does not** change arXiv/OpenAlex retrieval. If hybrid is off or fails, **TF–IDF** rerank (`ENABLE_SEMANTIC_RERANK`) may still apply.

**Ranking defaults** (in code, not only env): `WEIGHT_*` in `config.py`, per-source `SOURCE_CONFIDENCE`, and optional tunable composite weights via **`RANKING_WEIGHTS_JSON`** / **`RANKING_WEIGHTS_FILE`** (`app/core/ranking_weights.py`, `LearnableRankingWeights`).

---

## 5. End-to-end search pipeline

### 5.1 System architecture diagram

```mermaid
graph TD
    User((User query)) --> SA[SearchAgent]

    SA -->|PRF seed: OpenAlex on landmark titles only| OA_PRF[OpenAlex]
    SA -->|expand without PRF| QE1[QueryExpander.expand prf_terms empty]
    QE1 -->|landmarks in topic_profile| PRF[PRF term extraction]
    PRF -->|expand with PRF| QE2[QueryExpander.expand with prf_terms]
    QE2 -->|expanded dict| HSS[HybridSearchService]

    subgraph Staged retrieval
        HSS -->|Stage 1: literal + optional variants| ArXiv[arXiv API]
        HSS -->|Stage 1| OA[OpenAlex API]
        HSS -->|Stage 2 landmarks / subtopics| ArXiv
        HSS -->|Stage 2| OA
        HSS -->|Stage 3 progressive| ArXiv
        HSS -->|Stage 3| OA
        HSS -->|optional| Local[Local landmark fallback]
    end

    ArXiv --> Pool[Raw pool]
    OA --> Pool
    Local --> Pool

    Pool --> Dedup[Dedupe and merge]
    Dedup --> RS[RankingService]

    RS -->|optional hybrid / TF-IDF rerank| Final[Ranked papers]
    Final --> Analytics[AnalyticsService]
    Final --> UI[Streamlit app.py]
    Analytics --> UI
```

### 5.2 `SearchAgent.search(query, page, per_page)`

Defined in `app/services/search_agent.py`.

1. **Pseudo-relevance feedback (PRF)** — **Not** from the hybrid Stage 1 pool. The agent calls **`QueryExpander.expand(query, prf_terms=[])`** once, reads **`topic_profile["landmarks"][:2]`**, and runs **short OpenAlex** title/abstract retrieval **only** for those landmark strings (or **only the user query** if landmarks are empty). Extracted terms feed the second expansion pass so the LLM is grounded in on-domain vocabulary.

2. **`QueryExpander.expand(query, prf_terms=...)`** (second call) — Same public API as the first pass: structural expansion plus optional Groq JSON (`expanded_queries`, `semantic_keywords`, `topic_profile` with **landmarks**, **exclusions**, etc.) and **`retrieval_bundles`**. The agent sets **`enable_offline_landmark_fallback=True`** on the dict for resilience.

3. **`HybridSearchService.search(expanded, per_source)`** — **Demand-driven** stages: light Stage 1 (arXiv + OpenAlex per variant), optional landmark and subtopic fan-out, recovery if arXiv is empty, optional relevance-feedback keyword discovery on the pool, optional **progressive** multi-page fetch, dedupe, hybrid **lexical + topic** scoring, min-score filter, source spread, and **`last_accounting`** (including **`fan_out_all_variants`**, **`arxiv_search_sort_by`**, **`query_complexity`**, **`stage1_query_count`**). **Broad** queries (`query_complexity == "broad"`) apply a **per-source cap (50)** *before* dedupe/filter, and the same cap limits progressive fetch for that request.

4. **`RankingService.rank_papers(...)`** — Learnable-style composite weights, title / landmark / intent logic, optional **hybrid BM25 + embedding** or **TF–IDF** rerank. When **`topic_profile["exclusions"]`** is non-empty, a **soft embedding penalty** on abstracts reduces scores for papers similar to exclusion phrases. **`landmark_title_match`** distinguishes **canonical** landmark titles from **derivative** substring titles so one expansion path does not dominate. Per-paper **`ranking_reasons`** explain the score.

5. **Pagination** — `page` / `per_page` clamped against the ranked list.

6. **`AnalyticsService.compute_summary(ranked, query=...)`** — feeds Insights.

7. **Return payload** — `ranked_papers`, paginated `papers`, `total_found`, `source_counts`, **`result_accounting`** (hybrid pipeline + rank cap fields), `analytics`, `topic_profile`, expansion fields. Search UI filtering/sorting is implemented in **`app/frontend/app.py`** (see **§10**).

### 5.3 Staged retrieval (detail)

- **Stage 1** builds query strings via **`_build_stage1_queries`**: the **user `original`** string is always first. With **`FAN_OUT_ALL_VARIANTS=false`** (default), Stage 1 uses **one** variant for **broad** queries, up to **two** for **moderate**, **three** for **narrow**—closer to typing a query on **arXiv.org** without blasting every LLM synonym. With **`true`**, more variants from `expanded_queries` are allowed (previous wider behavior).
- **arXiv** calls use **`ARXIV_SEARCH_SORT_BY`** (relevance vs submission vs last-updated date). **Disk** results expire after **`ARXIV_DISK_CACHE_TTL_SECONDS`** (default one hour) so listings can track the live catalog.
- **Per-call caps** use `min(per_source_limit, ARXIV_PER_QUERY_CAP)` and OpenAlex equivalent; **progressive** pass respects **`ARXIV_PROGRESSIVE_*`** / **`OPENALEX_PROGRESSIVE_*`** and **`RETRIEVAL_SOFT_CAP`**.
- **Landmark injection** and **subtopic fan-out** run only when the pool is below internal thresholds.
- **Local landmarks**: `local_landmarks.fallback_landmarks_for_topic` when enabled and sources are unhealthy.

### 5.4 Deduplication and ancestry

- Dedup key: **normalized title** (lowercase, alphanumeric).
- On merge: **citations-richer** record preferred; **topic tags** unioned; **`source`** comma-joined if multiple origins; **`retrieval_path`** merged so UI/debug can see live vs cache vs local vs OpenAlex tags.

### 5.5 Post-retrieval filters

After scoring, papers must pass **minimum** `semantic_score` and `topic_relevance_score` thresholds; if too few survive, the service **relaxes** using abstract length and other fallbacks, and can inject local landmarks when the filtered set is still empty.

---

## 6. Core data models

### 6.1 `Paper` (`app/schemas/paper.py`)

| Field | Description |
|-------|-------------|
| `id`, `title`, `abstract`, `authors`, `published_date`, `source`, `url` | Core bibliographic identity. `source` may be comma-separated after merge. |
| `citations`, `influential_score` | Citation-related signals. |
| `keywords`, `institution_names`, `topic_tags`, `venue` | Enrichment / analytics. |
| `semantic_score`, `topic_relevance_score` | Hybrid relevance (0–1). |
| `inferred_topic_tags` | Derived categories (e.g. transformer subtopics). |
| `retrieval_path` | Traceability: e.g. `arxiv`, `openalex_live`, `openalex_cache`, `local_landmark`. |
| `doi`, `arxiv_id`, `openalex_work_id` | Optional deduplication keys from sources. |
| `ranking_reasons` | Dict: composite breakdown, intent, hybrid/TF-IDF debug when used. |
| `bm25_score`, `embedding_score`, `hybrid_relevance_score` | Normalized BM25 / embedding / fused hybrid (rerank pool only; otherwise `0`). |

### 6.2 `AnalyticsSummary` (`app/schemas/analytics.py`)

Extends basic counts with **subtopic_distribution**, **venue_distribution**, **source_distribution**, **year_subtopic_trends**, **top_subtopics**, **top_author_impact**, **top_cited_papers**, **llm_insight**, plus classic **top_authors**, **top_keywords**, **monthly_counts**, **trend_status**, etc.

---

## 7. External services

### 7.1 arXiv (`app/services/arxiv_service.py`)

- **Global inter-request spacing** (~3.5s class-level) to reduce HTTP 429.
- **Exponential backoff** with jitter on 429 / errors; limited retries.
- **In-memory LRU** cache and **disk cache** under `.cache/arxiv_cache.json`; disk entries honor **`ARXIV_DISK_CACHE_TTL_SECONDS`** (falls back to **`DISK_CACHE_TTL_SECONDS`** if unset).
- **`search_papers(query, page, per_page, sort_by)`** — `sort_by` is one of `relevance`, `submittedDate`, `lastUpdatedDate` (wired from **`ARXIV_SEARCH_SORT_BY`** in hybrid search).
- **`search_papers_up_to`** — multi-page fetch for progressive retrieval; respects the same **`sort_by`**.
- Normalizes API results into **`Paper`** instances (`source="arxiv"`).

### 7.2 OpenAlex (`app/services/openalex_service.py`)

- Base URL: `https://api.openalex.org`.
- **User-Agent** string set for polite identification.
- **`OPENALEX_MAILTO`** appended when configured.
- **Serialized / spaced** requests (`_min_interval_s`, `_request_lock`).
- **`search_papers(query, per_page, *, offset=0)`** — maps **`offset`** to OpenAlex **`page`**; LRU/disk cache keys include **page** so different pages do not collide.
- **`search_papers_paginated`** — cursor-based deep paging for progressive fetch (separate from single-page cache).
- **LRU memory cache** + **disk cache** (`.cache/openalex_cache.json`) + **failure cache** (`.cache/openalex_failures.json`).
- **`last_call`** metadata per search: network calls, cache hits, `rate_limited`, `returned`, **`total_matches_reported`** from OpenAlex `meta.count`, `status` (`ok` | `cached` | `rate_limited` | `empty` | `error` | …).
- Conditional retry on **429** only when `Retry-After` is very short; otherwise fails fast into cooldown paths upstream.

---

## 8. Query expansion (`app/services/query_expander.py`)

**Design:** query-driven expansion with **no hardcoded topic dictionaries**. Structural heuristics always run; **Groq** (`langchain-groq`, `FAST_MODEL`) enriches when `GROQ_API_KEY` is set.

- **`expand(query, prf_terms=None)`** — Public API unchanged: returns `original`, `expanded_queries`, `semantic_keywords`, **`query_complexity`** (`broad` \| `moderate` \| `narrow`), **`topic_profile`** (topic, aliases, acronym, **landmarks**, subtopics, **exclusions**, parent/child topics, datasets, benchmarks, methods, model families), and **`retrieval_bundles`** (`broad`, `landmark_titles`, `acronym`, `subtopics`).
- **Structural pass** (`_generic_expand`) — acronym-style detection, quoted multi-word variants, light keyword extraction, parent-topic hint for downstream profile.
- **LLM pass** (`_llm_expand`) — JSON-only prompt; **`prf_terms`** (from SearchAgent PRF) are injected into the prompt when non-empty so expansions stay grounded. For short **broad architecture** queries, extra instructions push **exclusions** and discourage off-domain application variants.
- **Merge and caps** — deduped `expanded_queries` (≤8) and `semantic_keywords` (≤14); LLM profile fields merge with heuristics in **`_build_generic_topic_profile`**.

---

## 9. Ranking (`app/services/ranking_service.py`)

- **Composite score** from `LearnableRankingWeights` (`app/core/ranking_weights.py`): primary relevance (blend of hybrid **topic** vs **semantic**), citations (with optional cites-per-year blend), recency, source confidence.
- **Title boosts** — exact / prefix / token-overlap rules; gated by topic relevance so weak-topic papers do not inherit large title boosts.
- **Landmark relevance** — uses **`landmark_title_match.landmark_phrase_anchor_strength`** so only **canonical** or **tight** title matches get the large anchor boost; **derivative** titles (extra words, embedded phrase) get smaller boosts (aligns hybrid `_topic_relevance_score` behavior).
- **Registry** — `local_landmarks.registry_boost_and_survey_flag` for a small structured boost where applicable.
- **Intent** — `query_intent.classify_query_intent` adjusts recency / survey handling.
- **Exclusions** — optional keyword-only **`exclusion_phrases`** from `topic_profile["exclusions"]`: cosine similarity of abstract embeddings vs exclusion phrases applies **`score *= (1 - 0.15 * max_similarity)`** when exclusions are non-empty (same embedding stack as hybrid rerank when enabled).
- **Optional rerank** — hybrid BM25+embedding (`ENABLE_HYBRID_RERANK`) or TF–IDF (`ENABLE_SEMANTIC_RERANK`); **`ranking_reasons`** carry component breakdowns.

---

## 10. Frontend (Streamlit)

The app is a **single Streamlit file**: `app/frontend/app.py`. A **sidebar radio** (`Home`, `Search`, `Insights`, `Chat`) dispatches to `render_home`, `render_search`, `render_insights`, and `render_chat` (there are no separate `pages/*.py` entry files in the current tree).

| Area | Purpose |
|------|---------|
| **Search** | Hybrid search box, **AI query expansion** display, pipeline metrics, **Focus** (subset of ranked pool) + **Sort** + filters + pagination, per-paper relevance and **`ranking_reasons`**, **result accounting** expander (retrieved → dedup → filter → ranked; `fan_out_all_variants`, `arxiv_search_sort_by` when present). |
| **Insights** | Plotly charts and tables from `AnalyticsSummary`. |
| **Chat** | Literature-aware chat using Groq. |

**Run the app** (repository root, `.env` with `GROQ_API_KEY` for validation):

```bash
pip install -r requirements.txt
streamlit run app/frontend/app.py
```

`app.py` prepends the repo root to `sys.path` so the `app` package imports correctly.

---

## 11. Result accounting

`HybridSearchService.last_accounting` is attached to the API/UI as `result_accounting` (and augmented in `SearchAgent` with `final_result_count`, `page_result_count`, `page`, `per_page`, `max_page`).

**Per source** (e.g. `sources.openalex`):

- `source_total_matches` — OpenAlex `meta.count` when available.
- `source_fetched_count` — records returned from that provider this run (aggregated metric).
- `source_kept_count` — papers in the **final filtered list** whose merged `source` includes that name.
- `status`, `cache_hits`, `rate_limited`, `raw_pool_count`, `after_dedup_count`, `after_filter_count`, dedup/filter removal estimates.

**Pipeline** block: `raw_pool_count`, `after_dedup_count`, `after_filter_count`, `query_complexity`, `stage1_query_count`, **`fan_out_all_variants`**, **`arxiv_search_sort_by`**, `arxiv_throttled`, plus `filter_thresholds` when present.

**UI “OpenAlex ancestry”** uses `source_counts["openalex"]` over the **full ranked list**, counting papers that still carry `openalex` in the merged `source` string — so merged arXiv+OpenAlex rows still count as OpenAlex-contributing.

---

## 12. Testing

### 12.1 Unit tests (`tests/unit/`)

- `test_query_expander.py` — expansion shape, fallbacks, LLM parsing behavior.
- `test_hybrid_search_service.py` — staged retrieval, `_build_stage1_queries`, dedup, relevance, mocks.
- `test_landmark_title_match.py` — canonical vs derivative landmark strength.
- `test_ranking_service.py` — scoring invariants and exclusion-penalty wiring (mocked embeddings where needed).
- `test_search_agent.py` — orchestration (including double `expand` for PRF).
- `test_analytics_service.py` — analytics aggregations.

Run:

```bash
pytest tests/unit/ -q
```

### 12.2 Coverage / integration (`tests/coverage/`)

- **`ground_truth.py`** — `GROUND_TRUTH` topics with `must_find` / `should_find` keyword lists.
- **`test_topic_coverage.py`** — live **SearchAgent** against real APIs; measures **must/should recall**, **MRR**, **multi-source spread**; slower and sensitive to **429** / network.

Run (example):

```bash
pytest tests/coverage/ -k transformers --tb=short
```

Thresholds are documented at the top of `test_topic_coverage.py`.

---

## 13. Operations and troubleshooting

| Symptom | Likely cause | Mitigation |
|---------|----------------|------------|
| Startup error: missing `GROQ_API_KEY` | `settings.validate()` | Set key in `.env`. |
| OpenAlex always zero / `rate_limited` | 429 or no mailto | Set `OPENALEX_MAILTO`, reduce parallel manual runs, rely on cache; inspect **Result accounting** in Search UI. |
| arXiv 429 | Too-frequent requests | Spacing + backoff + disk cache; staged plan and **`FAN_OUT_ALL_VARIANTS=false`** reduce parallel query load. |
| Results feel “stale” on arXiv | Long disk TTL or sort order | Lower **`ARXIV_DISK_CACHE_TTL_SECONDS`**; try **`ARXIV_SEARCH_SORT_BY=lastUpdatedDate`** for catalog churn (may reorder vs relevance). |
| Too many off-topic variants | LLM expansion dominates retrieval | Keep **`FAN_OUT_ALL_VARIANTS=false`**; tune **`topic_profile.exclusions`** via the LLM prompt rules in `query_expander.py`. |
| “OpenAlex 0” but papers exist | All OpenAlex rows merged into arXiv-only display title | Check **ancestry** count and `retrieval_path` on cards; accounting **raw_pool_count** vs **after_dedup_count**. |
| Streamlit `ModuleNotFoundError: app` | Wrong CWD or missing package | Run from repo root; ensure `app/__init__.py` exists. |

---

## 14. Related documents

- **`tests/coverage/test_topic_coverage.py` docstring** — How recall metrics are defined and how to run coverage tests.
- **`ADJUSTMENT_PLAN.md`** — Optional engineering notes for iterative changes.

---

## 15. Maintenance notes

- When changing retrieval or ranking, update **unit tests** and, when possible, run a **subset** of coverage tests to avoid long CI loops.
- **`.cache/*.json`** files hold machine-local state; treat them as optional artifacts for reproducibility across machines.
- Keep **UI labels** aligned with accounting fields whenever metrics semantics change (corpus total vs fetched vs final set).

---

## 16. Known biases, limitations, and mitigations

This section records **structural** behaviors and risks operators should expect. It is grounded in how the pipeline is built (sources, caps, ranker, expansion), not in any single bad run.

### 16.1 Retrieval bias (corpus and volume)

- **OpenAlex vs arXiv volume** — For each Stage‑1 query variant, hybrid fetches up to **`OPENALEX_PER_QUERY_CAP`** (default **150**) and **`ARXIV_PER_QUERY_CAP`** (default **75**) works per call. With **two** Stage‑1 variants (e.g. broad query + fan‑out on), raw contribution from OpenAlex can approach **2×150** vs **2×75** from arXiv before dedupe — OpenAlex numerically dominates the **raw pool**. OpenAlex is a **bibliographic index** (works across fields and years), not a preprint feed; it skews toward **older, highly cited** items relative to brand‑new preprints.
- **Mitigations / tuning** — **`FAN_OUT_ALL_VARIANTS=false`** (default) reduces Stage‑1 to **one** variant for **broad** queries, halving that asymmetry. **`query_complexity == "broad"`** also applies a **per‑source cap of 50** before dedupe/filter. Operators can lower **`OPENALEX_PER_QUERY_CAP`** or raise **`ARXIV_PER_QUERY_CAP`** in `.env` to rebalance pools (watch rate limits).
- **arXiv domain coverage** — arXiv is strong for **CS, physics, math** and thinner for much of **biology, social science, and humanities**. Queries whose vocabulary matches CS (e.g. “transformer architecture”) will retrieve more than cross‑disciplinary phrasing (e.g. “transformer models in clinical NLP”); that is **corpus skew**, not a bug in dedupe.

### 16.2 Ranking bias (citations, landmarks, recency)

- **Citations vs relevance** — The composite score weights **citations** (with an optional **cites‑per‑year** blend). A **2024** paper with modest citations can still rank below a **2019** paper with hundreds of citations when other signals are similar; that is **structural prestige bias**, only partly offset by recency and topic signals.
- **Landmark / title overlap (“rich get richer”)** — Sharing tokens with famous titles (“Attention…”, “BERT”, “Transformer”) used to inflate both hybrid topic signals and ranker boosts. **Mitigations in code**: **`landmark_title_match.landmark_phrase_anchor_strength`** downgrades **derivative** titles (prefix extensions, embedded phrases) so application or parody titles do not get the same anchor boost as the canonical paper; hybrid **`_topic_relevance_score`** and **`_relevance_score`** use the same idea. **`topic_profile["exclusions"]`** plus the ranker’s **embedding soft penalty** further push down abstracts that match exclusion phrases when the LLM fills exclusions.

### 16.3 Query expansion bias (LLM and PRF)

- **Groq / small LLM** — Expansion reflects **English‑dominant, CS‑heavy** training priors. Niche, multilingual, or non‑CS fields may get synonyms and subtopics that drift toward anglophone ML wording.
- **PRF** — Earlier designs that fed PRF from a **noisy first‑pass pool** biased the second expand pass toward whatever dominated retrieval. **Current behavior**: PRF terms are seeded **only** from **OpenAlex** runs on **`topic_profile["landmarks"][:2]`**, or from the **literal user query** if landmarks are empty — **not** from the Stage‑1 hybrid pool (`search_agent.py`).

### 16.4 Deduplication limitation

- **Title‑only key** — `deduplication` merges on **normalized title**. The **same work** under a **different** title (e.g. arXiv preprint title vs. published venue title) can appear **twice**, inflating counts and splitting rank/score across two rows. Improving this would require stronger keys (**DOI**, **OpenAlex work id**, **arXiv id**) when both sides expose them — a known follow‑up, not implemented as title‑only dedupe.

### 16.5 Structural limitations (evidence and “learning”)

- **No full text** — Retrieval and ranking use **titles, abstracts, tags, and metadata** only. Contributions that live mainly in **methods or tables** are easy to **underrank** when the abstract is high‑level (common in empirical ML).
- **`LearnableRankingWeights` is not online learning** — Weights are **editable** via **`RANKING_WEIGHTS_JSON`** / **`RANKING_WEIGHTS_FILE`** (`app/core/ranking_weights.py`); there is **no** feedback loop from clicks, explicit judgments, or continuous training. Biases in default weights persist until **configuration or code** changes.

### 16.6 Practical takeaway

For **established English CS/ML** topics with dense literature, results tend to look strong because **source mix, expansion, and citation signals** align. For **niche, recent, non‑CS, or non‑English** research, the same design choices **compound**: lower arXiv coverage, OpenAlex prestige skew, LLM expansion drift, and abstract‑only evidence. Use **accounting logs**, **exclusions**, **env caps**, and **manual weight JSON** when you need to steer behavior for those regimes.

---

*Keep this document in sync when retrieval, expansion, ranking, or UI entrypoints change. For authoritative behavior, use the cited modules and tests in the repository.*
