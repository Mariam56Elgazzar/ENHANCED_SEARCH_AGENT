"""
Hybrid Search Service
Combines ArXiv (keyword) and OpenAlex (concept/keyword) results across all
LLM-expanded query variants, deduplicates, and scores each paper using a
multi-tier relevance algorithm.

Semantic Scholar has been removed due to intermittent API reliability issues.
"""
import re
import sys
import threading
from typing import List, Dict

from app.schemas.paper import Paper


class HybridSearchService:
    """
    Strategy
    --------
    1. For every expanded query string, fire searches against ArXiv AND
       OpenAlex concurrently (threads).
    2. Collect all results into a single pool.
    3. Deduplicate by normalised title — keep the richest record (most
       citations + merged topic tags).
    4. Score each paper with a multi-tier relevance algorithm:
         Tier 1 – Exact expanded-query phrase found in TITLE          (up to 0.60)
         Tier 2 – Exact expanded-query phrase found in ABSTRACT/TAGS  (up to 0.40)
         Tier 3 – Keyword token overlap in TITLE                      (up to 0.50)
         Tier 4 – Keyword token overlap in ABSTRACT + TAGS            (up to 0.30)
         Bonus  – Multi-word keyword phrase match in title             (up to 0.10)
    5. Return the deduplicated, relevance-annotated list; only papers with
       at least a minimal relevance signal are kept.
    """

    # Noise words that should not count toward token-overlap hits
    _STOPWORDS = frozenset({
        "a", "an", "the", "of", "in", "on", "at", "to", "for",
        "and", "or", "with", "by", "is", "are", "was", "be",
        "via", "from", "using", "based", "towards", "over",
    })

    def __init__(self, arxiv_service, openalex_service, semantic_service=None):
        self.arxiv = arxiv_service
        self.openalex = openalex_service
        # semantic_service retained for backward-compat but not called

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def search(
        self,
        expanded: dict,       # output of QueryExpander.expand()
        per_source: int = 20, # results per source per query variant
    ) -> List[Paper]:
        """
        Returns a deduplicated, relevance-scored list of Paper objects.
        Each paper has its `semantic_score` attribute set (0-1 float).
        """
        queries  = expanded.get("expanded_queries", [expanded.get("original", "")])
        keywords = [kw.lower() for kw in expanded.get("semantic_keywords", [])]
        original = expanded.get("original", queries[0] if queries else "")

        pool: List[Paper] = []
        lock = threading.Lock()

        def _run(fn, *args):
            try:
                results = fn(*args)
                with lock:
                    pool.extend(results)
            except Exception as e:
                print(f"[HybridSearch] source error ({fn.__name__}): {e}", file=sys.stderr)

        threads: List[threading.Thread] = []

        # ── ArXiv: keyword search across ALL expanded query variants ──────────
        for q in queries:
            threads.append(threading.Thread(
                target=_run,
                args=(self.arxiv.search_papers, q, 1, per_source),
                daemon=True,
            ))

        # ── OpenAlex: concept search across the first 4 variants ─────────────
        for q in queries[:4]:
            threads.append(threading.Thread(
                target=_run,
                args=(self.openalex.search_papers, q, per_source),
                daemon=True,
            ))

        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=25)   # hard per-thread timeout

        print(f"[HybridSearch] Raw pool: {len(pool)} papers", file=sys.stderr)

        # ── Deduplicate ───────────────────────────────────────────────────────
        unique = self._deduplicate(pool)
        print(f"[HybridSearch] After dedup: {len(unique)} papers", file=sys.stderr)

        # ── Score relevance ───────────────────────────────────────────────────
        for paper in unique:
            paper.semantic_score = self._relevance_score(
                paper, keywords, queries, original
            )

        # Sort by score descending
        unique.sort(key=lambda p: p.semantic_score, reverse=True)

        # Keep papers that have any relevance signal; guarantee at least 10 papers
        MIN_KEEP = 10
        filtered = [p for p in unique if p.semantic_score > 0.0]
        if len(filtered) < MIN_KEEP:
            # Fall back: include top-N by abstract length as a proxy for richness
            extras = [p for p in unique if p not in filtered]
            extras.sort(key=lambda p: len(p.abstract), reverse=True)
            filtered += extras[: MIN_KEEP - len(filtered)]

        return filtered

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _normalise_title(title: str) -> str:
        """Lowercase, strip punctuation — used as dedup key."""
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
                existing = seen[key]
                # Merge topic tags from both records
                merged_tags = list(set(existing.topic_tags + paper.topic_tags))
                if paper.citations > existing.citations:
                    paper.topic_tags = merged_tags
                    # Preserve abstract from the richer source
                    if len(existing.abstract) > len(paper.abstract):
                        paper.abstract = existing.abstract
                    seen[key] = paper
                else:
                    existing.topic_tags = merged_tags
                    if len(paper.abstract) > len(existing.abstract):
                        existing.abstract = paper.abstract
        return list(seen.values())

    def _relevance_score(
        self,
        paper: Paper,
        keywords: List[str],
        expanded_queries: List[str],
        original: str,
    ) -> float:
        """
        Multi-tier relevance score (clamped to [0, 1]):

        Tier 1 (≤0.60): An expanded query phrase appears verbatim in the title.
        Tier 2 (≤0.40): An expanded query phrase appears in abstract / tags.
        Tier 3 (≤0.50): Fraction of keyword tokens that hit in the title.
        Tier 4 (≤0.30): Fraction of keyword tokens that hit in abstract + tags.
        Bonus  (≤0.10): A multi-word keyword phrase appears verbatim in title.
        """
        if not keywords and not expanded_queries:
            return 0.0

        title_lower    = paper.title.lower()
        abstract_lower = paper.abstract.lower()
        tags_text      = " ".join(paper.topic_tags).lower()
        full_text      = abstract_lower + " " + tags_text

        score = 0.0

        # ── Tier 1: exact query phrase in TITLE ───────────────────────────────
        for q in expanded_queries:
            if q and q.lower() in title_lower:
                score += 0.60
                break

        # ── Tier 2: exact query phrase in ABSTRACT / TAGS ─────────────────────
        if score < 0.50:   # avoid double-counting close hits
            for q in expanded_queries:
                if q and q.lower() in full_text:
                    score += 0.40
                    break

        # ── Build clean token set (without stopwords) ─────────────────────────
        all_tokens: set[str] = set()
        for kw in keywords:
            all_tokens.update(kw.lower().split())
        all_tokens -= self._STOPWORDS

        if all_tokens:
            # ── Tier 3: token overlap in TITLE ───────────────────────────────
            title_hits  = sum(1 for w in all_tokens if w in title_lower)
            score += (title_hits / len(all_tokens)) * 0.50

            # ── Tier 4: token overlap in ABSTRACT + TAGS ─────────────────────
            full_hits   = sum(1 for w in all_tokens if w in full_text)
            score += (full_hits / len(all_tokens)) * 0.30

        # ── Bonus: multi-word keyword phrase verbatim in title ────────────────
        for kw in keywords:
            if len(kw.split()) > 1 and kw.lower() in title_lower:
                score += 0.10
                break

        return round(min(score, 1.0), 4)
