"""
Unit tests — QueryExpander
Tests both the LLM path (mocked) and the fallback path.
"""
import pytest
from unittest.mock import MagicMock, patch

pytest.importorskip("app")


class TestQueryExpanderFallback:
    """Tests that work without an LLM (offline fallback mode)."""

    def _make_expander_offline(self):
        from app.services.query_expander import QueryExpander
        expander = QueryExpander.__new__(QueryExpander)
        expander._available = False
        return expander

    def test_fallback_returns_original_query(self):
        expander = self._make_expander_offline()
        result = expander.expand("transformers")
        assert result["original"] == "transformers"

    def test_fallback_expanded_queries_contains_original(self):
        expander = self._make_expander_offline()
        result = expander.expand("neural networks")
        assert "neural networks" in result["expanded_queries"]

    def test_fallback_semantic_keywords_are_words(self):
        expander = self._make_expander_offline()
        result = expander.expand("deep learning")
        assert "deep" in result["semantic_keywords"]
        assert "learning" in result["semantic_keywords"]

    def test_fallback_result_schema(self):
        expander = self._make_expander_offline()
        result = expander.expand("anything")
        assert {"original", "expanded_queries", "semantic_keywords"} == set(result.keys())

    def test_fallback_non_empty_expanded_queries(self):
        expander = self._make_expander_offline()
        result = expander.expand("graph neural networks")
        assert len(result["expanded_queries"]) >= 1


class TestQueryExpanderLLMMocked:
    """Tests the LLM path with a mocked Groq response."""

    MOCK_JSON = """{
        "expanded_queries": [
            "transformers",
            "attention is all you need",
            "self-attention mechanism",
            "transformer architecture neural network"
        ],
        "semantic_keywords": [
            "transformer", "attention mechanism", "encoder decoder",
            "BERT", "GPT", "self-attention"
        ]
    }"""

    def _make_mocked_expander(self):
        from app.services.query_expander import QueryExpander
        expander = QueryExpander.__new__(QueryExpander)
        expander._available = True
        mock_msg = MagicMock()
        mock_msg.content = self.MOCK_JSON
        mock_llm = MagicMock()
        mock_llm.invoke.return_value = mock_msg
        expander.llm = mock_llm
        return expander

    def test_llm_expanded_queries_parsed(self):
        expander = self._make_mocked_expander()
        result = expander.expand("transformers")
        assert "attention is all you need" in result["expanded_queries"]

    def test_llm_semantic_keywords_parsed(self):
        expander = self._make_mocked_expander()
        result = expander.expand("transformers")
        assert "BERT" in result["semantic_keywords"]

    def test_llm_original_always_in_expanded(self):
        expander = self._make_mocked_expander()
        result = expander.expand("transformers")
        assert result["original"] == "transformers"
        assert "transformers" in result["expanded_queries"]

    def test_llm_cap_at_6_queries(self):
        from app.services.query_expander import QueryExpander
        expander = QueryExpander.__new__(QueryExpander)
        expander._available = True
        long_json = '{"expanded_queries": ["a","b","c","d","e","f","g","h"], "semantic_keywords": ["x"]}'
        mock_msg = MagicMock(); mock_msg.content = long_json
        mock_llm = MagicMock(); mock_llm.invoke.return_value = mock_msg
        expander.llm = mock_llm
        result = expander.expand("test")
        assert len(result["expanded_queries"]) <= 6

    def test_llm_fallback_on_json_error(self):
        from app.services.query_expander import QueryExpander
        expander = QueryExpander.__new__(QueryExpander)
        expander._available = True
        mock_msg = MagicMock(); mock_msg.content = "NOT JSON AT ALL"
        mock_llm = MagicMock(); mock_llm.invoke.return_value = mock_msg
        expander.llm = mock_llm
        # Should not raise — falls back gracefully
        result = expander.expand("transformers")
        assert result["original"] == "transformers"
