#papers → score each paper → sort descending
from datetime import datetime
from app.core.config import settings


class RankingService:
    """
    Composite scoring formula:
      score = W_relevance   * semantic_score      (keyword overlap vs. LLM keywords)
            + W_recency     * recency_score        (exponential decay over 10 years)
            + W_citations   * citation_score       (normalised, capped at 1)
            + W_source      * source_confidence    (per-source trust factor)

    The WEIGHT_RELEVANCE weight is applied only when a semantic_score is present
    (hybrid mode). In keyword-only mode every paper has semantic_score=0 so the
    weight redistributes naturally.
    """

    def rank_papers(self, papers, query_keywords: list = None):
        scored = []
        for paper in papers:
            score = self.score_paper(paper)
            scored.append((score, paper))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [paper for _, paper in scored]

    def score_paper(self, paper):
        recency_score   = self._recency_score(paper.published_date)
        citation_score  = min(paper.citations / 1000, 1.0)
        source_score    = settings.SOURCE_CONFIDENCE.get(paper.source, 0.5)
        semantic_score  = getattr(paper, "semantic_score", 0.0)

        return (
            settings.WEIGHT_RELEVANCE        * semantic_score  +
            settings.WEIGHT_RECENCY          * recency_score   +
            settings.WEIGHT_CITATIONS        * citation_score  +
            settings.WEIGHT_SOURCE_CONFIDENCE * source_score
        )

    def _recency_score(self, published_date: str):
        if not published_date:
            return 0.0
        days_old = (
            datetime.today().date()
            - datetime.fromisoformat(published_date).date()
        ).days
        return max(0.0, 1 - (days_old / 3650))