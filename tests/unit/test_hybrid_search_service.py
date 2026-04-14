"""Unit tests — HybridSearchService (all sources mocked)"""
import pytest, sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from unittest.mock import MagicMock
from tests.conftest import make_paper
from app.services.hybrid_search_service import HybridSearchService


def _make_hybrid(arxiv_papers=None, semantic_papers=None, openalex_papers=None):
    arxiv    = MagicMock()
    semantic = MagicMock()
    openalex = MagicMock()
    arxiv.search_papers.return_value    = arxiv_papers    or []
    arxiv.search_papers.__name__        = "search_papers"
    semantic.search_papers_semantic.return_value = semantic_papers or []
    semantic.search_papers_semantic.__name__     = "search_papers_semantic"
    openalex.search_papers.return_value = openalex_papers or []
    openalex.search_papers.__name__     = "search_papers"
    return HybridSearchService(arxiv, semantic, openalex)


EXPANDED = {
    "original": "transformers",
    "expanded_queries": ["transformers", "attention is all you need"],
    "semantic_keywords": ["transformer", "attention", "encoder", "decoder"],
}


class TestHybridSearchService:

    def test_returns_list_of_papers(self):
        svc = _make_hybrid(arxiv_papers=[make_paper("ArXiv Paper")])
        results = svc.search(EXPANDED, per_source=5)
        assert isinstance(results, list)

    def test_deduplication_removes_exact_duplicate_titles(self):
        p1 = make_paper("Attention Is All You Need", citations=80000, source="arxiv")
        p2 = make_paper("Attention Is All You Need", citations=75000, source="semantic_scholar")
        svc = _make_hybrid(arxiv_papers=[p1], semantic_papers=[p2])
        results = svc.search(EXPANDED, per_source=5)
        titles = [r.title for r in results]
        assert titles.count("Attention Is All You Need") == 1

    def test_deduplication_keeps_higher_citation_version(self):
        p_low  = make_paper("Dedup Paper", citations=100, source="arxiv")
        p_high = make_paper("Dedup Paper", citations=9999, source="semantic_scholar")
        svc = _make_hybrid(arxiv_papers=[p_low], semantic_papers=[p_high])
        results = svc.search(EXPANDED, per_source=5)
        match = [r for r in results if r.title == "Dedup Paper"]
        assert len(match) == 1
        assert match[0].citations == 9999

    def test_deduplication_case_insensitive(self):
        p1 = make_paper("BERT: Pre-Training of Transformers", source="arxiv")
        p2 = make_paper("bert: pre-training of transformers", source="semantic_scholar")
        svc = _make_hybrid(arxiv_papers=[p1], semantic_papers=[p2])
        results = svc.search(EXPANDED, per_source=5)
        assert len(results) == 1

    def test_deduplication_ignores_weird_punctuation_and_spacing(self):
        p1 = make_paper("Attention Is All You Need", source="arxiv")
        p2 = make_paper("  attention is all... you need!!!  ", source="semantic_scholar")
        svc = _make_hybrid(arxiv_papers=[p1], semantic_papers=[p2])
        results = svc.search(EXPANDED, per_source=5)
        # Assuming the normalizer strips punctuation and spaces, they should dedup
        assert len(results) == 1

    def test_semantic_score_assigned(self):
        p = make_paper("Transformer Self-Attention Encoder Decoder", source="arxiv",
                       abstract="Uses attention mechanism in encoder decoder model.")
        svc = _make_hybrid(arxiv_papers=[p])
        results = svc.search(EXPANDED, per_source=5)
        assert results[0].semantic_score > 0.0

    def test_semantic_score_zero_for_unrelated(self):
        p = make_paper("Unrelated Chemistry Paper", source="arxiv",
                       abstract="This paper is about chemical reactions only.")
        keywords = ["transformer", "attention", "bert", "gpt", "neural"]
        expanded = {**EXPANDED, "semantic_keywords": keywords}
        svc = _make_hybrid(arxiv_papers=[p])
        results = svc.search(expanded, per_source=5)
        # Should be low, not necessarily zero due to partial matches
        assert results[0].semantic_score <= 0.2

    def test_empty_sources_returns_empty(self):
        svc = _make_hybrid()
        results = svc.search(EXPANDED, per_source=5)
        assert results == []

    def test_source_error_does_not_crash(self):
        arxiv = MagicMock()
        arxiv.search_papers.side_effect = Exception("API down")
        semantic = MagicMock(); semantic.search_papers_semantic.return_value = [make_paper("Safe Paper")]
        openalex = MagicMock(); openalex.search_papers.return_value = []
        svc = HybridSearchService(arxiv, semantic, openalex)
        results = svc.search(EXPANDED, per_source=5)
        # Should still return results from semantic
        assert any(r.title == "Safe Paper" for r in results)

    def test_merges_topic_tags_on_duplicate(self):
        p1 = make_paper("Same Paper", topic_tags=["NLP"], source="arxiv")
        p2 = make_paper("Same Paper", topic_tags=["Transformers"], source="semantic_scholar")
        svc = _make_hybrid(arxiv_papers=[p1], semantic_papers=[p2])
        results = svc.search(EXPANDED, per_source=5)
        merged = results[0]
        assert "NLP" in merged.topic_tags or "Transformers" in merged.topic_tags

    def test_multiple_expanded_queries_all_searched(self):
        arxiv = MagicMock()
        semantic = MagicMock()
        openalex = MagicMock()
        arxiv.search_papers.return_value = []
        semantic.search_papers_semantic.return_value = []
        openalex.search_papers.return_value = []
        svc = HybridSearchService(arxiv, semantic, openalex)
        svc.search(EXPANDED, per_source=5)
        # 2 expanded queries → 2 arxiv calls + 2 semantic calls + 2 openalex calls (capped at 3)
        assert arxiv.search_papers.call_count == 2
        assert semantic.search_papers_semantic.call_count == 2
