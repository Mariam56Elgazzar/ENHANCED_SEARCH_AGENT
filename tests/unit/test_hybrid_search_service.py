"""Unit tests — HybridSearchService (all sources mocked)

Semantic Scholar has been removed from the pipeline; tests now cover
ArXiv + OpenAlex only.
"""
import pytest, sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from unittest.mock import MagicMock
from tests.conftest import make_paper
from app.services.hybrid_search_service import HybridSearchService


def _make_hybrid(arxiv_papers=None, openalex_papers=None):
    """Build a HybridSearchService with ArXiv and OpenAlex mocked."""
    arxiv    = MagicMock()
    openalex = MagicMock()

    arxiv.search_papers.return_value    = arxiv_papers    or []
    arxiv.search_papers.__name__        = "search_papers"
    openalex.search_papers.return_value = openalex_papers or []
    openalex.search_papers.__name__     = "search_papers"

    return HybridSearchService(arxiv_service=arxiv, openalex_service=openalex)


EXPANDED = {
    "original": "transformers",
    "expanded_queries": ["transformers", "attention is all you need"],
    "semantic_keywords": ["transformer", "attention", "encoder", "decoder"],
}


class TestHybridSearchService:

    def test_returns_list_of_papers(self):
        svc     = _make_hybrid(arxiv_papers=[make_paper("ArXiv Paper")])
        results = svc.search(EXPANDED, per_source=5)
        assert isinstance(results, list)

    def test_deduplication_removes_exact_duplicate_titles(self):
        p1 = make_paper("Attention Is All You Need", citations=80000, source="arxiv")
        p2 = make_paper("Attention Is All You Need", citations=75000, source="openalex")
        svc     = _make_hybrid(arxiv_papers=[p1], openalex_papers=[p2])
        results = svc.search(EXPANDED, per_source=5)
        titles  = [r.title for r in results]
        assert titles.count("Attention Is All You Need") == 1

    def test_deduplication_keeps_higher_citation_version(self):
        p_low  = make_paper("Dedup Paper", citations=100,  source="arxiv")
        p_high = make_paper("Dedup Paper", citations=9999, source="openalex")
        svc     = _make_hybrid(arxiv_papers=[p_low], openalex_papers=[p_high])
        results = svc.search(EXPANDED, per_source=5)
        match   = [r for r in results if r.title == "Dedup Paper"]
        assert len(match) == 1
        assert match[0].citations == 9999

    def test_deduplication_case_insensitive(self):
        p1 = make_paper("BERT: Pre-Training of Transformers", source="arxiv")
        p2 = make_paper("bert: pre-training of transformers",  source="openalex")
        svc     = _make_hybrid(arxiv_papers=[p1], openalex_papers=[p2])
        results = svc.search(EXPANDED, per_source=5)
        assert len(results) == 1

    def test_deduplication_ignores_weird_punctuation_and_spacing(self):
        p1 = make_paper("Attention Is All You Need",           source="arxiv")
        p2 = make_paper("  attention is all... you need!!!  ", source="openalex")
        svc     = _make_hybrid(arxiv_papers=[p1], openalex_papers=[p2])
        results = svc.search(EXPANDED, per_source=5)
        assert len(results) == 1

    def test_semantic_score_assigned(self):
        p = make_paper(
            "Transformer Self-Attention Encoder Decoder",
            source="arxiv",
            abstract="Uses attention mechanism in encoder decoder model.",
        )
        svc     = _make_hybrid(arxiv_papers=[p])
        results = svc.search(EXPANDED, per_source=5)
        assert results[0].semantic_score > 0.0

    def test_semantic_score_low_for_unrelated(self):
        p = make_paper(
            "Unrelated Chemistry Paper",
            source="arxiv",
            abstract="This paper is about chemical reactions only.",
        )
        keywords = ["transformer", "attention", "bert", "gpt", "neural"]
        expanded = {**EXPANDED, "semantic_keywords": keywords}
        svc     = _make_hybrid(arxiv_papers=[p])
        results = svc.search(expanded, per_source=5)
        # Should be low relevance
        assert results[0].semantic_score <= 0.3

    def test_empty_sources_returns_empty(self):
        svc     = _make_hybrid()
        results = svc.search(EXPANDED, per_source=5)
        assert results == []

    def test_source_error_does_not_crash(self):
        """A failing ArXiv source should not stop OpenAlex results from coming through."""
        arxiv    = MagicMock()
        openalex = MagicMock()
        arxiv.search_papers.side_effect   = Exception("API down")
        arxiv.search_papers.__name__      = "search_papers"
        openalex.search_papers.return_value = [make_paper("Safe Paper")]
        openalex.search_papers.__name__     = "search_papers"
        svc     = HybridSearchService(arxiv_service=arxiv, openalex_service=openalex)
        results = svc.search(EXPANDED, per_source=5)
        assert any(r.title == "Safe Paper" for r in results)

    def test_merges_topic_tags_on_duplicate(self):
        p1 = make_paper("Same Paper", topic_tags=["NLP"],          source="arxiv")
        p2 = make_paper("Same Paper", topic_tags=["Transformers"], source="openalex")
        svc     = _make_hybrid(arxiv_papers=[p1], openalex_papers=[p2])
        results = svc.search(EXPANDED, per_source=5)
        merged  = results[0]
        assert "NLP" in merged.topic_tags or "Transformers" in merged.topic_tags

    def test_multiple_expanded_queries_all_searched(self):
        """Each expanded query variant should trigger one ArXiv call and one OpenAlex call."""
        arxiv    = MagicMock()
        openalex = MagicMock()
        arxiv.search_papers.return_value    = []
        arxiv.search_papers.__name__        = "search_papers"
        openalex.search_papers.return_value = []
        openalex.search_papers.__name__     = "search_papers"

        svc = HybridSearchService(arxiv_service=arxiv, openalex_service=openalex)
        svc.search(EXPANDED, per_source=5)

        # EXPANDED has 2 query variants → 2 ArXiv calls, 2 OpenAlex calls
        assert arxiv.search_papers.call_count == 2
        assert openalex.search_papers.call_count == 2

    def test_relevance_score_title_match_scores_high(self):
        """A paper whose title contains an expanded query should score >= 0.6."""
        p = make_paper(
            "Attention Is All You Need",
            source="arxiv",
            abstract="We propose a new simple network architecture the Transformer.",
        )
        svc     = _make_hybrid(arxiv_papers=[p])
        results = svc.search(EXPANDED, per_source=5)
        assert results[0].semantic_score >= 0.6

    def test_min_keep_fallback_when_all_score_zero(self):
        """
        If every paper has score 0, the service should still return papers
        (up to MIN_KEEP) rather than an empty list.
        """
        papers = [
            make_paper(f"Unrelated Paper {i}", abstract="quantum chemistry biology")
            for i in range(12)
        ]
        no_kw_expanded = {
            "original": "xyz",
            "expanded_queries": ["xyz"],
            "semantic_keywords": [],   # no keywords → scores will be 0
        }
        svc     = _make_hybrid(arxiv_papers=papers)
        results = svc.search(no_kw_expanded, per_source=20)
        # MIN_KEEP = 10, so we should get at least some papers back
        assert len(results) > 0
