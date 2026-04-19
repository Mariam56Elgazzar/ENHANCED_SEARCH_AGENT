"""
Offline ranking / retrieval metrics for evaluation and coverage tests.

Implements Precision@K, Recall@K (when ground-truth set provided), NDCG@K,
MRR, source diversity, subtopic diversity, and a simple freshness score for
recent-query scenarios.

Improvements in this version:
- safer validation for ``k`` and ``reference_year``
- stronger typing and small reusable helpers
- support for dates, datetimes, ints, and strings in freshness scoring
- optional normalized-string handling to reduce accidental misses
- aggregate reporting helper for common evaluation bundles
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Callable, Dict, Iterable, Mapping, Optional, Sequence, Set


def _safe_k(k: int) -> int:
    """Clamp k to a non-negative integer."""
    try:
        return max(0, int(k))
    except (TypeError, ValueError):
        return 0


def _normalize_text(value: Any) -> str:
    """Basic normalization for text comparisons."""
    return str(value).strip().lower()


def _extract_year(value: Any) -> Optional[int]:
    """
    Extract a publication year from common input types:
    - int year
    - string starting with YYYY
    - datetime/date objects
    """
    if value is None:
        return None

    if isinstance(value, int):
        return value if 1000 <= value <= 9999 else None

    if isinstance(value, datetime):
        return value.year

    if isinstance(value, date):
        return value.year

    text = str(value).strip()
    if len(text) >= 4 and text[:4].isdigit():
        year = int(text[:4])
        return year if 1000 <= year <= 9999 else None

    return None


def mean_reciprocal_rank(
    ranked_items: Sequence[str],
    is_relevant: Callable[[str], bool],
) -> float:
    """MRR over a single ranked list of item ids or titles."""
    for i, item in enumerate(ranked_items, start=1):
        if is_relevant(item):
            return 1.0 / i
    return 0.0


def precision_at_k(
    ranked_items: Sequence[str],
    relevant_set: Set[str],
    k: int,
    *,
    normalize_strings: bool = False,
) -> float:
    """Precision@K with optional lowercase/strip normalization."""
    k = _safe_k(k)
    if k == 0:
        return 0.0

    top = list(ranked_items)[:k]
    if not top:
        return 0.0

    if normalize_strings:
        rel = {_normalize_text(x) for x in relevant_set}
        hits = sum(1 for x in top if _normalize_text(x) in rel)
    else:
        hits = sum(1 for x in top if x in relevant_set)

    return hits / min(k, len(top))


def recall_at_k(
    ranked_items: Sequence[str],
    relevant_set: Set[str],
    k: int,
    *,
    normalize_strings: bool = False,
) -> float:
    """Recall@K with optional lowercase/strip normalization."""
    k = _safe_k(k)
    if not relevant_set or k == 0:
        return 0.0

    if normalize_strings:
        top = {_normalize_text(x) for x in list(ranked_items)[:k]}
        rel = {_normalize_text(x) for x in relevant_set}
        hits = len(rel & top)
        return hits / len(rel) if rel else 0.0

    top = set(list(ranked_items)[:k])
    hits = len(relevant_set & top)
    return hits / len(relevant_set)


def dcg_at_k(gains: Sequence[float], k: int) -> float:
    """DCG from a pre-aligned list of relevance gains (best first)."""
    k = _safe_k(k)
    if k == 0:
        return 0.0

    total = 0.0
    for i, g in enumerate(gains[:k], start=1):
        gain = max(0.0, float(g))
        total += (2.0 ** gain - 1.0) / math.log2(i + 1)
    return total


def ndcg_at_k(
    ranked_items: Sequence[str],
    relevance: Mapping[str, float],
    k: int,
    *,
    normalize_strings: bool = False,
) -> float:
    """
    NDCG@K given a map from item key -> nonnegative relevance (e.g. 0/1 or graded).
    Items missing from ``relevance`` are treated as 0.
    """
    k = _safe_k(k)
    if k == 0:
        return 0.0

    if normalize_strings:
        normalized_relevance = {_normalize_text(key): max(0.0, float(val)) for key, val in relevance.items()}
        gains = [normalized_relevance.get(_normalize_text(x), 0.0) for x in ranked_items[:k]]
        ideal = sorted(normalized_relevance.values(), reverse=True)[:k]
    else:
        safe_relevance = {str(key): max(0.0, float(val)) for key, val in relevance.items()}
        gains = [safe_relevance.get(str(x), 0.0) for x in ranked_items[:k]]
        ideal = sorted(safe_relevance.values(), reverse=True)[:k]

    while len(ideal) < len(gains):
        ideal.append(0.0)

    dcg = dcg_at_k(gains, k)
    idcg = dcg_at_k(ideal[: len(gains)], k)
    return (dcg / idcg) if idcg > 0 else 0.0


def source_diversity_count(ranked_papers: Sequence[object], k: int) -> int:
    """Distinct ``source`` values (splitting comma-merged) in top-K."""
    k = _safe_k(k)
    if k == 0:
        return 0

    sources: Set[str] = set()
    for p in ranked_papers[:k]:
        src = getattr(p, "source", "") or ""
        for part in str(src).split(","):
            s = part.strip().lower()
            if s:
                sources.add(s)
    return len(sources)


def subtopic_diversity_count(ranked_papers: Sequence[object], k: int) -> int:
    """Distinct inferred topic tags in top-K."""
    k = _safe_k(k)
    if k == 0:
        return 0

    tags: Set[str] = set()
    for p in ranked_papers[:k]:
        for t in getattr(p, "inferred_topic_tags", []) or []:
            tag = str(t).lower().strip()
            if tag:
                tags.add(tag)
    return len(tags)


def freshness_score_for_recent_query(
    ranked_papers: Sequence[object],
    k: int,
    reference_year: int,
    *,
    recent_window_years: int = 2,
) -> float:
    """
    Average recency signal: fraction of top-K papers with publication year
    >= reference_year - recent_window_years.
    """
    k = _safe_k(k)
    if k == 0:
        return 0.0

    try:
        reference_year = int(reference_year)
    except (TypeError, ValueError):
        return 0.0

    if reference_year < 1000 or reference_year > 9999:
        return 0.0

    recent_window_years = max(0, int(recent_window_years))
    window = reference_year - recent_window_years

    ok = 0
    n = 0
    for p in ranked_papers[:k]:
        year = _extract_year(getattr(p, "published_date", None))
        if year is not None:
            n += 1
            if year >= window:
                ok += 1
    return ok / n if n else 0.0


def exact_paper_recovery(
    ranked_titles: Sequence[str],
    target_normalized_titles: Iterable[str],
    normalize: Callable[[str], str],
) -> float:
    """
    Fraction of targets whose normalized form equals some ranked title
    (after normalization). Useful for landmark recovery beyond substring heuristics.
    """
    targets = [normalize(t) for t in target_normalized_titles]
    if not targets:
        return 0.0

    ranked_norm = {normalize(t) for t in ranked_titles}
    hits = sum(1 for t in targets if t in ranked_norm)
    return hits / len(targets)


@dataclass(frozen=True)
class EvaluationReport:
    """Common bundled evaluation outputs for a single ranked result set."""

    k: int
    precision_at_k: float
    recall_at_k: float
    ndcg_at_k: float
    mrr: float
    source_diversity_at_k: int
    subtopic_diversity_at_k: int
    freshness_at_k: Optional[float] = None


def build_evaluation_report(
    ranked_items: Sequence[str],
    ranked_papers: Sequence[object],
    relevant_set: Set[str],
    relevance: Mapping[str, float],
    is_relevant: Callable[[str], bool],
    k: int,
    *,
    reference_year: Optional[int] = None,
    recent_window_years: int = 2,
    normalize_strings: bool = False,
) -> EvaluationReport:
    """
    Build a compact evaluation bundle for tests and offline analysis.
    """
    k = _safe_k(k)
    freshness = None
    if reference_year is not None:
        freshness = freshness_score_for_recent_query(
            ranked_papers,
            k,
            reference_year,
            recent_window_years=recent_window_years,
        )

    return EvaluationReport(
        k=k,
        precision_at_k=precision_at_k(
            ranked_items,
            relevant_set,
            k,
            normalize_strings=normalize_strings,
        ),
        recall_at_k=recall_at_k(
            ranked_items,
            relevant_set,
            k,
            normalize_strings=normalize_strings,
        ),
        ndcg_at_k=ndcg_at_k(
            ranked_items,
            relevance,
            k,
            normalize_strings=normalize_strings,
        ),
        mrr=mean_reciprocal_rank(ranked_items, is_relevant),
        source_diversity_at_k=source_diversity_count(ranked_papers, k),
        subtopic_diversity_at_k=subtopic_diversity_count(ranked_papers, k),
        freshness_at_k=freshness,
    )
