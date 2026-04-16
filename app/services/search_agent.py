"""
Hybrid Search Agent
Orchestrates:
  1. QueryExpander        — LLM expands user query into variants + semantic keywords
  2. HybridSearchService  — fans out to ArXiv + OpenAlex (Semantic Scholar removed)
  3. RankingService       — composite score (relevance + recency + citations + source)
  4. AnalyticsService     — computes summary stats for the Insights page
"""
import sys
from app.services.arxiv_service import ArxivService
from app.services.openalex_service import OpenAlexService
from app.services.analytics_service import AnalyticsService
from app.services.ranking_service import RankingService
from app.services.hybrid_search_service import HybridSearchService
from app.services.query_expander import QueryExpander


class SearchAgent:
    def __init__(self):
        self.arxiv_service     = ArxivService()
        self.openalex_service  = OpenAlexService()
        self.analytics_service = AnalyticsService()
        self.ranking_service   = RankingService()
        self.query_expander    = QueryExpander()
        self.hybrid_service    = HybridSearchService(
            arxiv_service    = self.arxiv_service,
            openalex_service = self.openalex_service,
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def search(self, query: str, page: int = 1, per_page: int = 10) -> dict:
        """
        Full hybrid search pipeline:
          query → expand → multi-source fan-out → deduplicate
                → multi-tier relevance score → rank → paginate → analytics
        """

        # 1. Query expansion via LLM (or built-in acronym map)
        print(f"[SearchAgent] Expanding query: {query!r}", file=sys.stderr)
        expanded = self.query_expander.expand(query)
        print(
            f"[SearchAgent] Expanded to {len(expanded['expanded_queries'])} variants: "
            f"{expanded['expanded_queries']}",
            file=sys.stderr,
        )

        # 2. Fetch generously so the ranking step has a rich candidate pool
        # Each source × each query variant → fetch per_source papers
        # We request 3× per_page per source so ranking has real choices
        fetch_per_source = max(per_page * 3, 25)
        all_papers = self.hybrid_service.search(
            expanded=expanded,
            per_source=fetch_per_source,
        )
        print(f"[SearchAgent] Candidate pool after dedup: {len(all_papers)}", file=sys.stderr)

        # 3. Rank (composite: semantic relevance + recency + citations + source trust)
        ranked = self.ranking_service.rank_papers(
            all_papers,
            query_keywords=expanded["semantic_keywords"],
        )

        # 4. Paginate
        start       = (page - 1) * per_page
        page_papers = ranked[start: start + per_page]

        # 5. Analytics over the full ranked pool (pass query for LLM insight)
        analytics = self.analytics_service.compute_summary(ranked, query=query)

        # 6. Source counts
        source_counts: dict = {}
        for p in ranked:
            source_counts[p.source] = source_counts.get(p.source, 0) + 1

        return {
            "query":             query,
            "expanded_queries":  expanded["expanded_queries"],
            "semantic_keywords": expanded["semantic_keywords"],
            "total_found":       len(ranked),
            "source_counts":     source_counts,
            "papers":            page_papers,
            "analytics":         analytics,
        }