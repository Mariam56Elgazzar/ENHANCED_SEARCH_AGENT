"""Tests for Search UI filter/sort helpers."""

from app.frontend.search_view_utils import build_search_view, paper_composite_score
from app.schemas.paper import Paper


def _p(title: str, composite: float, citations: int = 0, date: str = "2020-01-01") -> Paper:
    return Paper(
        id=title,
        title=title,
        abstract="",
        authors=[],
        published_date=date,
        source="arxiv",
        url="",
        citations=citations,
        ranking_reasons={"composite": composite},
    )


def test_paper_composite_score_prefers_ranking_reasons() -> None:
    p = _p("a", 0.88, citations=100)
    assert paper_composite_score(p) == 0.88


def test_top10_preserves_order_under_relevance_sort() -> None:
    papers = [_p(str(i), 1.0 - i * 0.01) for i in range(15)]
    out = build_search_view(papers, view_filter="top10", sort_mode="relevance", min_relevance=0.0)
    assert [p.title for p in out] == [str(i) for i in range(10)]


def test_high_relevance_threshold() -> None:
    papers = [_p("lo", 0.2), _p("hi", 0.6), _p("mid", 0.4)]
    out = build_search_view(papers, view_filter="high_relevance", sort_mode="relevance", min_relevance=0.35)
    assert [p.title for p in out] == ["hi", "mid"]


def test_sort_citations() -> None:
    papers = [_p("a", 0.9, citations=1), _p("b", 0.5, citations=99), _p("c", 0.5, citations=50)]
    out = build_search_view(papers, view_filter="all", sort_mode="citations", min_relevance=0.0)
    assert [p.title for p in out] == ["b", "c", "a"]
