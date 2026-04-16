"""
Ranking Service
Produces a composite score for each paper and returns them sorted descending.

Score formula
─────────────
  composite = W_relevance  × semantic_score      ← keyword / phrase overlap
            + W_recency    × recency_score        ← exponential decay (10-year window)
            + W_citations  × citation_score       ← log-normalised, capped at 1
            + W_source     × source_confidence    ← per-source trust factor

Weights (from config):
  WEIGHT_RELEVANCE         = 0.65   (dominant — semantic score quality is high)
  WEIGHT_RECENCY           = 0.15
  WEIGHT_CITATIONS         = 0.15
  WEIGHT_SOURCE_CONFIDENCE = 0.05
"""
import math
from datetime import datetime
from app.core.config import settings


class RankingService:

    def rank_papers(self, papers, query_keywords: list = None):
        scored = [(self.score_paper(p), p) for p in papers]
        scored.sort(key=lambda x: x[0], reverse=True)
        return [paper for _, paper in scored]

    def score_paper(self, paper) -> float:
        recency_score   = self._recency_score(paper.published_date)
        citation_score  = self._citation_score(paper.citations)
        source_score    = settings.SOURCE_CONFIDENCE.get(paper.source, 0.5)
        semantic_score  = getattr(paper, "semantic_score", 0.0)

        return (
            settings.WEIGHT_RELEVANCE         * semantic_score  +
            settings.WEIGHT_RECENCY           * recency_score   +
            settings.WEIGHT_CITATIONS         * citation_score  +
            settings.WEIGHT_SOURCE_CONFIDENCE * source_score
        )

    @staticmethod
    def _recency_score(published_date: str) -> float:
        """Exponential decay: score = 1 at today, ~0.37 at 10 years old."""
        if not published_date:
            return 0.0
        try:
            days_old = (
                datetime.today().date()
                - datetime.fromisoformat(published_date).date()
            ).days
            # e^(-λt) where λ = ln(2)/1825 ≈ 0.000379 (half-life ~5 years)
            return math.exp(-0.000379 * max(days_old, 0))
        except Exception:
            return 0.0

    @staticmethod
    def _citation_score(citations: int) -> float:
        """
        Log-normalised citation score.
        0 citations → 0.0
        10 citations → ~0.50
        100 citations → ~0.75
        1000+ citations → near 1.0
        """
        if not citations or citations <= 0:
            return 0.0
        return min(math.log1p(citations) / math.log1p(1000), 1.0)