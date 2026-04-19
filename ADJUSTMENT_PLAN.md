# DATA2DASH — Enhanced Hybrid Search Agent
## PROFESSIONAL ADJUSTMENT PLAN

Addressing: Search Coverage | Latency | Query Expansion
April 2025

---

### Executive Summary
This document presents a structured, prioritized improvement plan for the DATA2DASH research search platform. Three core limitations have been identified through architectural review: insufficient search result coverage, high end-to-end query latency, and a query expansion engine that underserves unfamiliar or cross-domain topics. Each limitation is analyzed with root causes, and a concrete set of changes is prescribed across code, configuration, and infrastructure.

| Limitation | Severity | Primary Fix | Effort |
| :--- | :--- | :--- | :--- |
| **L1 — Incomplete Search Results** | HIGH | Raise caps + add Semantic Scholar | Medium |
| **L2 — High Query Latency** | HIGH | Async + response streaming | Medium-High |
| **L3 — Narrow Query Expansion** | MEDIUM | LLM-driven semantic expansion | Low-Medium |

---

### Limitation 1 — Incomplete Search Results

#### 1.1 Problem Statement
Users currently receive fewer results than the academic literature contains on their topic. The retrieval pipeline is constrained by conservative per-source caps, a single-pass progressive fetch strategy, and the absence of Semantic Scholar — a high-precision academic index that was removed from the live pipeline due to reliability concerns but not replaced.

#### 1.2 Root Causes
- `ARXIV_PER_QUERY_CAP` defaults to 50 and `OPENALEX_PER_QUERY_CAP` to 200 — far below what both APIs can return for broad topics.
- Progressive fetch limits (`ARXIV_PROGRESSIVE_MAX_TOTAL` = 800, `OPENALEX_PROGRESSIVE_MAX_TOTAL` = 2500) cap the ceiling even when more results exist.
- The staged retrieval plan escalates to additional stages only when the pool is small — not when coverage across subtopics is incomplete.
- Semantic Scholar (removed) contributed unique papers not indexed on arXiv or OpenAlex, and no equivalent was added.
- `HYBRID_FILTER_MIN_SEMANTIC` (0.05) and `HYBRID_FILTER_MIN_TOPIC` (0.06) may prune borderline-relevant papers on broad queries.

#### 1.3 Recommended Changes

**A — Raise Retrieval Caps in .env**
These are zero-code changes. Apply them immediately to increase the ceiling of what can be retrieved per search session.

| Variable | Current Default | Recommended | Impact |
| :--- | :--- | :--- | :--- |
| `ARXIV_PER_QUERY_CAP` | 50 | 200 | 4× |
| `OPENALEX_PER_QUERY_CAP` | 200 | 500 | 2.5× |
| `ARXIV_PROGRESSIVE_MAX_TOTAL` | 800 | 3000 | 3.75× |
| `OPENALEX_PROGRESSIVE_MAX_TOTAL` | 2500 | 8000 | 3.2× |
| `ARXIV_PROGRESSIVE_MAX_PAGES` | 40 | 80 | 2× |
| `OPENALEX_PROGRESSIVE_MAX_PAGES` | 40 | 80 | 2× |
| `HYBRID_FILTER_MIN_SEMANTIC` | 0.05 | 0.02 | More recall |
| `HYBRID_FILTER_MIN_TOPIC` | 0.06 | 0.02 | More recall |
| `RETRIEVAL_SOFT_CAP` | 5000 | 15000 | Full corpus |

**B — Re-integrate Semantic Scholar via a Resilient Wrapper**
Create `app/services/semantic_scholar_service.py` with circuit-breaker logic: if 3 consecutive requests fail or return 429, the service enters a 5-minute cooldown (like the OpenAlex pattern) and logs a warning. Wire it back into `HybridSearchService.search()` as a parallel source alongside arXiv and OpenAlex.
- Use the `SEMANTIC_SCHOLAR_API_KEY` already present in Settings for authenticated requests (10 req/s vs 1 req/s unauthenticated).
- Dedup key (normalized title) already handles cross-source overlaps — no schema changes needed.
- Add `source_confidence` for `semantic_scholar` in `config.py` (suggested: 0.85, slightly below arxiv's 0.9).

**C — Subtopic-Driven Multi-Bundle Fetching**
Modify `HybridSearchService` to iterate over `retrieval_bundles['subtopics']` and issue a fetch per subtopic (bounded by a new `SUBTOPIC_FETCH_CAP` env variable, default 100 per subtopic). This guarantees coverage across niche sub-areas even when the primary query is broad.

**D — Source-Spread Enforcement After Retrieval**
Extend `_ensure_source_spread()` in `HybridSearchService` to enforce minimum paper counts per subtopic, not just per source. If any subtopic has fewer than `MIN_SUBTOPIC_PAPERS` (env, default 10), trigger a targeted supplemental fetch before deduplication.

#### 1.4 Expected Outcome
- Result counts increase 3–5× for broad academic topics.
- Re-integrating Semantic Scholar adds ~15–25% unique papers.
- Subtopic bundles eliminate coverage gaps on niche sub-areas.

---

### Limitation 2 — High Query Latency

#### 2.1 Problem Statement
The end-to-end search pipeline takes too long. Users on broad topics may wait tens of seconds, degrading experience. Primary contributors are sequential API calls, synchronous LLM expansion, and no result streaming.

#### 2.2 Root Causes
- `HybridSearchService.search()` issues arXiv and OpenAlex calls sequentially.
- `QueryExpander._llm_expand()` blocks the pipeline synchronously.
- arXiv inter-request spacing is set to ~3.5 seconds globally (even on cache hits).
- Progressive fetch runs after staged retrieval completes.
- Streamlit re-renders the full page on each state update.

#### 2.3 Recommended Changes

**A — Parallelize arXiv and OpenAlex Staged Calls**
Replace sequential stage execution with `concurrent.futures.ThreadPoolExecutor`.

**B — Run LLM Expansion Concurrently with Initial Retrieval**
Submit `_llm_expand()` to a thread pool at the same time as the structural expansion.

**C — Stream Progressive Results to Streamlit UI**
Use Streamlit's `st.empty()` placeholder with a generator pattern to stream results.

**D — Tiered Cache Strategy**
Replace flat JSON caches with SQLite for L2 caching, improving performance and concurrency.

**E — Reduce arXiv Spacing for Cached Queries**
Modify `ArxivService` to skip the spacing delay when a request resolves to a cache hit.

#### 2.4 Expected Outcome
- Time-to-first-result reduced by 40–50%.
- Streamed UI eliminates dead wait.

---

### Limitation 3 — Query Expansion Not Sufficiently Generic

#### 3.1 Problem Statement
Despite the generic-first rewrite, `QueryExpander` relies on heuristics that fail on compound terms, and the LLM uses a single basic prompt.

#### 3.2 Root Causes
- Generic Structural Expansion fails on complex multi-word concepts.
- `_llm_expand` uses a single prompt with no exploration of intent space.
- No relevance feedback loop.

#### 3.3 Recommended Changes

**A — Structured LLM Expansion Prompt**
Replace the single-call prompt with a structured JSON format requesting synonyms, broader terms, narrower terms, cross_domain terms, and seminal authors.

**B — Intent Classification Before Expansion**
Add intent categorization (Concept lookup, Survey, Cross-domain, Comparative).

**C — Relevance-Feedback Query Refinement**
Add a pseudo-relevance feedback loop extracting top 10 paper n-grams to refine the progressive fetch.

**D — Cross-Domain Decomposition**
Split multi-domain queries logically to ensure fetch coverage across both domains independently.

**E — Expand Curated Dictionaries via Auto-Discovery**
Offline enrichment job to refresh dictionaries.

---

### Implementation Roadmap

#### Phase 1 — Quick Wins (Week 1)
- Raise all retrieval caps and filter thresholds in `.env` (L1-A).
- Replace single-call LLM prompt with structured JSON prompt (L3-A).
- Add cache-hit bypass for arXiv inter-request spacing (L2-E).
- Lower `HYBRID_FILTER_MIN_SEMANTIC` and `HYBRID_FILTER_MIN_TOPIC` to 0.02.

#### Phase 2 — Core Architecture (Weeks 2–4)
- Parallelize arXiv + OpenAlex staged calls.
- Run LLM expansion concurrently.
- Add intent classifier.
- Implement relevance feedback and subtopic-driven fetching.

#### Phase 3 — Coverage & Cache (Weeks 5–8)
- Re-integrate Semantic Scholar with circuit-breaker.
- SQLite caches.
- Cross-domain decomposition.

#### Phase 4 — Streaming UI & Redis (Weeks 9–12)
- Progressive result streaming.
- Auto-discovery enrichment.

---

### Appendix — Configuration Reference
```env
# DATA2DASH — Recommended .env (Post-Adjustment Plan)
GROQ_API_KEY=<your-key>
OPENALEX_MAILTO=<your-email>
SEMANTIC_SCHOLAR_API_KEY=<your-key>

# Retrieval caps (L1-A)
ARXIV_PER_QUERY_CAP=200
OPENALEX_PER_QUERY_CAP=500
ARXIV_PROGRESSIVE_MAX_TOTAL=3000
OPENALEX_PROGRESSIVE_MAX_TOTAL=8000
ARXIV_PROGRESSIVE_MAX_PAGES=80
OPENALEX_PROGRESSIVE_MAX_PAGES=80
RETRIEVAL_SOFT_CAP=15000
SUBTOPIC_FETCH_CAP=100

# Relevance filters (L1-A, relaxed)
HYBRID_FILTER_MIN_SEMANTIC=0.02
HYBRID_FILTER_MIN_TOPIC=0.02

# Parallelism and LLM (L2)
ENABLE_PARALLEL_STAGED_FETCH=true
ENABLE_ASYNC_LLM_EXPAND=true
CACHE_BACKEND=sqlite

# Query expansion (L3)
ENABLE_INTENT_CLASSIFICATION=true
ENABLE_RELEVANCE_FEEDBACK=true
RELEVANCE_FEEDBACK_MAX_TERMS=20
ENABLE_CROSS_DOMAIN_DECOMPOSE=true
```
