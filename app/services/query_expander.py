"""
Query Expander Service
Expands a user query into related terms, synonyms, and known canonical paper titles
using an LLM (Groq). This is the foundation of the hybrid search agent.
"""
import json
import re
import sys
from app.core.config import settings


class QueryExpander:
    """
    Uses an LLM to expand a query into multiple search variants:
      - Canonical / full technical name
      - Alternative phrasings
      - Related sub-topics
    """

    def __init__(self):
        try:
            from langchain_groq import ChatGroq
            self.llm = ChatGroq(
                model=settings.FAST_MODEL,
                api_key=settings.GROQ_API_KEY,
                temperature=0.2,
                max_tokens=512,
            )
            self._available = True
        except Exception as e:
            print(f"[QueryExpander] LLM unavailable: {e}", file=sys.stderr)
            self._available = False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def expand(self, query: str) -> dict:
        """
        Returns a dict:
          {
            "original": str,
            "expanded_queries": [str, ...],     # all variants to search
            "semantic_keywords": [str, ...],    # keywords for re-ranking
          }
        """
        if not self._available:
            return self._fallback(query)

        try:
            return self._llm_expand(query)
        except Exception as e:
            print(f"[QueryExpander] LLM expansion failed: {e}", file=sys.stderr)
            return self._fallback(query)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _llm_expand(self, query: str) -> dict:
        prompt = f"""You are an expert academic search assistant.
Given a user query about a research topic, your task is to generate search variants that will maximise recall across academic databases (arXiv, Semantic Scholar, OpenAlex).

User query: "{query}"

Return a JSON object with exactly these keys:
- "expanded_queries": a list of 4-6 search strings. Include:
    * The original query
    * The canonical / full technical name (e.g. "attention mechanism transformer" for "transformers")
    * Well-known landmark paper titles that are the most cited work on this topic
    * Alternative terminology or synonyms
- "semantic_keywords": a list of 5-10 important keywords/concepts related to the topic for relevance scoring

Return ONLY valid JSON, no markdown, no explanation.

Example for query "transformers":
{{
  "expanded_queries": [
    "transformers",
    "attention is all you need",
    "self-attention mechanism",
    "transformer architecture neural network",
    "multi-head attention",
    "BERT GPT transformer language model"
  ],
  "semantic_keywords": [
    "transformer", "attention mechanism", "self-attention", "encoder decoder",
    "multi-head attention", "positional encoding", "BERT", "GPT", "sequence to sequence",
    "natural language processing"
  ]
}}
"""
        response = self.llm.invoke(prompt)
        raw = response.content.strip()

        # Strip markdown code fences if present
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)

        data = json.loads(raw)

        expanded = data.get("expanded_queries", [query])
        keywords = data.get("semantic_keywords", [query])

        # Always ensure original is first
        if query not in expanded:
            expanded.insert(0, query)

        return {
            "original": query,
            "expanded_queries": expanded[:6],     # cap at 6
            "semantic_keywords": keywords[:10],
        }

    def _fallback(self, query: str) -> dict:
        """Simple rule-based fallback when LLM is unavailable."""
        words = query.lower().split()
        return {
            "original": query,
            "expanded_queries": [query],
            "semantic_keywords": words,
        }
