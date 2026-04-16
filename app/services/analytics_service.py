# papers → counts/grouping/statistics → analytics summary
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from app.schemas.analytics import AnalyticsSummary


class AnalyticsService:

    def compute_summary(self, papers, query: str = "") -> AnalyticsSummary:
        total_papers        = len(papers)
        papers_last_30_days = self._count_recent_papers(papers, 30)
        top_authors         = self._top_authors(papers)
        top_keywords        = self._top_keywords(papers)
        monthly_counts      = self._monthly_counts(papers)
        trend_status        = self._trend_status(monthly_counts)
        avg_citations       = self._avg_citations(papers)
        max_citations       = max((p.citations for p in papers), default=0)
        year_distribution   = self._year_distribution(papers)
        field_distribution  = self._field_distribution(papers)
        top_cited_papers    = self._top_cited_papers(papers, limit=5)
        llm_insight         = self._generate_llm_insight(
            papers, query, trend_status, top_keywords, avg_citations
        )

        return AnalyticsSummary(
            total_papers=total_papers,
            papers_last_30_days=papers_last_30_days,
            top_authors=top_authors,
            top_keywords=top_keywords,
            monthly_counts=monthly_counts,
            trend_status=trend_status,
            avg_citations=avg_citations,
            max_citations=max_citations,
            year_distribution=year_distribution,
            field_distribution=field_distribution,
            top_cited_papers=top_cited_papers,
            llm_insight=llm_insight,
        )

    # ------------------------------------------------------------------
    # Existing helpers (unchanged)
    # ------------------------------------------------------------------

    def _count_recent_papers(self, papers, days: int) -> int:
        cutoff = datetime.today().date() - timedelta(days=days)
        return sum(
            1 for p in papers
            if p.published_date and self._safe_date(p.published_date) >= cutoff
        )

    def _top_authors(self, papers, limit: int = 8):
        counter: Counter = Counter()
        for paper in papers:
            counter.update(a for a in paper.authors if a.strip())
        return counter.most_common(limit)

    def _top_keywords(self, papers, limit: int = 10):
        counter: Counter = Counter()
        for paper in papers:
            counter.update(t for t in paper.topic_tags if t.strip())
        return counter.most_common(limit)

    def _monthly_counts(self, papers) -> dict:
        counts: dict = defaultdict(int)
        for paper in papers:
            if paper.published_date:
                try:
                    dt  = datetime.fromisoformat(paper.published_date)
                    key = dt.strftime("%Y-%m")
                    counts[key] += 1
                except Exception:
                    pass
        return dict(sorted(counts.items()))

    def _trend_status(self, monthly_counts: dict) -> str:
        values = list(monthly_counts.values())
        if len(values) < 2:
            return "Stable"
        if values[-1] > values[-2]:
            return "📈 Rising"
        if values[-1] < values[-2]:
            return "📉 Declining"
        return "➡️ Stable"

    # ------------------------------------------------------------------
    # New helpers
    # ------------------------------------------------------------------

    def _avg_citations(self, papers) -> float:
        if not papers:
            return 0.0
        return round(sum(p.citations for p in papers) / len(papers), 1)

    def _year_distribution(self, papers) -> dict:
        counts: dict = defaultdict(int)
        for paper in papers:
            if paper.published_date:
                try:
                    year = str(datetime.fromisoformat(paper.published_date).year)
                    counts[year] += 1
                except Exception:
                    pass
        return dict(sorted(counts.items()))

    def _field_distribution(self, papers) -> dict:
        counts: dict = Counter()
        for paper in papers:
            for tag in paper.topic_tags:
                if tag.strip():
                    counts[tag.strip()] += 1
        # Return top 12 fields
        return dict(counts.most_common(12))

    def _top_cited_papers(self, papers, limit: int = 5) -> list:
        sorted_papers = sorted(papers, key=lambda p: p.citations, reverse=True)
        result = []
        for p in sorted_papers[:limit]:
            result.append({
                "title":     p.title,
                "citations": p.citations,
                "url":       p.url,
                "year":      p.published_date[:4] if p.published_date else "N/A",
                "authors":   p.authors[:2],
                "source":    p.source,
            })
        return result

    def _generate_llm_insight(
        self,
        papers,
        query: str,
        trend: str,
        top_keywords,
        avg_citations: float,
    ) -> str:
        """Generate a 3-4 sentence research landscape summary using the LLM."""
        if not papers:
            return ""
        try:
            from app.core.config import settings
            from langchain_groq import ChatGroq

            top_kw = ", ".join(kw for kw, _ in top_keywords[:6]) or "N/A"
            years  = sorted(
                set(
                    p.published_date[:4]
                    for p in papers
                    if p.published_date and len(p.published_date) >= 4
                )
            )
            year_range = f"{years[0]}–{years[-1]}" if len(years) > 1 else (years[0] if years else "N/A")

            prompt = f"""You are a research trend analyst. Write a concise 3-sentence paragraph (max 80 words) summarising the research landscape for the topic: "{query}".

Facts to include:
- {len(papers)} papers retrieved, published across {year_range}
- Trend status: {trend}
- Average citations per paper: {avg_citations}
- Dominant research themes / fields: {top_kw}

Be specific, insightful, and academic in tone. Do NOT use bullet points. Write flowing prose only."""

            llm = ChatGroq(
                api_key=settings.GROQ_API_KEY,
                model=settings.FAST_MODEL,
                temperature=0.3,
                max_tokens=200,
            )
            response = llm.invoke(prompt)
            return response.content.strip()
        except Exception as e:
            print(f"[AnalyticsService] LLM insight failed: {e}", file=sys.stderr)
            return ""

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    @staticmethod
    def _safe_date(date_str: str):
        try:
            return datetime.fromisoformat(date_str).date()
        except Exception:
            return datetime.min.date()