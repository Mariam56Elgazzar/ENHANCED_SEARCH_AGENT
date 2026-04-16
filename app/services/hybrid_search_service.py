"""
Hybrid Search Service
Combines ArXiv (keyword), Semantic Scholar (semantic), and OpenAlex (concept)
results across all LLM-expanded query variants, deduplicates, and scores each
paper for relevance against the original query keywords.
"""
import sys
import threading
from typing import List, Dict
from app.schemas.paper import Paper


class HybridSearchService:
    """
    Strategy
    --------
    1. For every expanded query string, fire searches against ArXiv AND
       Semantic Scholar AND OpenAlex concurrently (threads).
    2. Collect all results into a single pool.
    3. Deduplicate by (normalised title) – keep the copy with the highest
       citation count since it may come from a richer source.
    4. Score each paper's relevance against the semantic keywords extracted
       by the query expander (simple token-overlap TF-style score).
    5. Return the deduplicated, relevance-annotated list.
    """

    def __init__(self, arxiv_service, semantic_service, openalex_service):
        self.arxiv = arxiv_service
        self.semantic = semantic_service
        self.openalex = openalex_service

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def search(
        self,
        expanded: dict,          # output of QueryExpander.expand()
        per_source: int = 10,    # how many results to request per source per query
    ) -> List[Paper]:
        """
        Returns a deduplicated, relevance-scored list of Paper objects.
        Each paper gains a `semantic_score` attribute (0-1 float).
        """
        queries = expanded.get("expanded_queries", [expanded["original"]])
        keywords = [kw.lower() for kw in expanded.get("semantic_keywords", [])]

        pool: List[Paper] = []
        lock = threading.Lock()

        def _run(fn, *args):
            try:
                results = fn(*args)
                with lock:
                    pool.extend(results)
            except Exception as e:
                print(f"[HybridSearch] source error ({fn.__name__}): {e}", file=sys.stderr)

        threads = []

        # ---- ArXiv: keyword search across all expanded queries ------------
        for q in queries:
            t = threading.Thread(
                target=_run,
                args=(self.arxiv.search_papers, q, 1, per_source),
                daemon=True,
            )
            threads.append(t)

        # ---- Semantic Scholar: semantic search across all expanded queries
        for q in queries:
            t = threading.Thread(
                target=_run,
                args=(self.semantic.search_papers_semantic, q, per_source),
                daemon=True,
            )
            threads.append(t)

        # ---- OpenAlex: concept search across expanded queries (fewer) ----
        for q in queries[:3]:          # 3 variants is plenty for OpenAlex
            t = threading.Thread(
                target=_run,
                args=(self.openalex.search_papers, q, per_source),
                daemon=True,
            )
            threads.append(t)

        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=25)         # hard timeout per thread

        # ---- Deduplicate ------------------------------------------------
        unique = self._deduplicate(pool)

        # ---- Score relevance against semantic keywords -------------------
        filtered_unique = []
        for paper in unique:
            paper.semantic_score = self._relevance_score(paper, keywords, queries)
            if paper.semantic_score > 0.0:
                filtered_unique.append(paper)

        return filtered_unique

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _normalise_title(title: str) -> str:
        """Lowercase, strip punctuation for dedup key."""
        import re
        return re.sub(r"[^a-z0-9 ]", "", title.lower()).strip()

    def _deduplicate(self, papers: List[Paper]) -> List[Paper]:
        seen: Dict[str, Paper] = {}
        for paper in papers:
            key = self._normalise_title(paper.title)
            if not key:
                continue
            if key not in seen:
                seen[key] = paper
            else:
                # Keep the richer record (higher citation count)
                existing = seen[key]
                if paper.citations > existing.citations:
                    # Preserve the source with more data but keep higher citations
                    paper.topic_tags = list(set(paper.topic_tags + existing.topic_tags))
                    seen[key] = paper
                else:
                    existing.topic_tags = list(set(existing.topic_tags + paper.topic_tags))
        return list(seen.values())

    @staticmethod
    def _relevance_score(paper: Paper, keywords: List[str], expanded_queries: List[str]) -> float:
        """
        Token-overlap score with exact match boosting. 
        Calculates overlap based on individual words from the semantic keywords 
        and gives a heavy relevance boost if ANY of the expanded query variants 
        (like spelled-out acronyms) are found.
        """
        if not keywords and not expanded_queries:
            return 0.0
            
        text = (
            paper.title.lower()
            + " "
            + paper.abstract.lower()
            + " "
            + " ".join(paper.topic_tags).lower()
        )
        
        # 1. Exact phrase boost in title
        score = 0.0
        for q in expanded_queries:
            if q and q.lower() in paper.title.lower():
                score += 0.5
                break
        
        if score == 0.0:
            for q in expanded_queries:
                if q and q.lower() in text:
                    score += 0.2
                    break

        # 2. Token overlap logic
        # Split keywords into individual words to avoid missing partial phrase overlaps
        all_words = set()
        for kw in keywords:
            all_words.update(kw.lower().split())
            
        if all_words:
            hits = sum(1 for w in all_words if w in text)
            token_score = hits / len(all_words)
            score += (token_score * 0.5) # Provide up to 0.5 points for token overlap

        return round(min(score, 1.0), 4)
