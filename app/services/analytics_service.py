#papers -> counts/grouping/statistics -> analytics summary
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from app.schemas.analytics import AnalyticsSummary


class AnalyticsService:
    def compute_summary(self, papers):
        total_papers = len(papers)
        papers_last_30_days = self._count_recent_papers(papers, 30)
        top_authors = self._top_authors(papers)
        top_keywords = self._top_keywords(papers)
        monthly_counts = self._monthly_counts(papers)
        trend_status = self._trend_status(monthly_counts)

        return AnalyticsSummary(
            total_papers=total_papers,
            papers_last_30_days=papers_last_30_days,
            top_authors=top_authors,
            top_keywords=top_keywords,
            monthly_counts=monthly_counts,
            trend_status=trend_status
        )

    def _count_recent_papers(self, papers, days: int):
        cutoff = datetime.today().date() - timedelta(days=days)
        return sum(
            1 for p in papers
            if p.published_date and datetime.fromisoformat(p.published_date).date() >= cutoff
        )

    def _top_authors(self, papers, limit: int = 5):
        counter = Counter()
        for paper in papers:
            counter.update(paper.authors)
        return counter.most_common(limit)

    def _top_keywords(self, papers, limit: int = 5):
        counter = Counter()
        for paper in papers:
            counter.update(paper.topic_tags)
        return counter.most_common(limit)

    def _monthly_counts(self, papers):
        counts = defaultdict(int)
        for paper in papers:
            if paper.published_date:
                dt = datetime.fromisoformat(paper.published_date)
                key = dt.strftime("%Y-%m")
                counts[key] += 1
        return dict(sorted(counts.items()))

    def _trend_status(self, monthly_counts):
        values = list(monthly_counts.values())
        if len(values) < 2:
            return "Stable"
        if values[-1] > values[-2]:
            return "Rising"
        if values[-1] < values[-2]:
            return "Declining"
        return "Stable"