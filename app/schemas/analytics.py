"""
Structured analytics summary schema for DATA2DASH.

Improvements in this version:
- stronger typing for nested records
- validation for numeric consistency
- immutable dataclasses for safer reuse
- helper properties for common checks
- safer ``from_dict`` / ``to_dict`` round-tripping
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Mapping, Tuple


@dataclass(frozen=True)
class TopAuthorImpact:
    author: str
    papers: int = 0
    citations: int = 0
    avg_citations: float = 0.0

    def __post_init__(self) -> None:
        if self.papers < 0:
            raise ValueError("papers must be non-negative")
        if self.citations < 0:
            raise ValueError("citations must be non-negative")
        if self.avg_citations < 0:
            raise ValueError("avg_citations must be non-negative")


@dataclass(frozen=True)
class TopCitedPaper:
    title: str
    citations: int = 0
    url: str = ""
    year: int | None = None

    def __post_init__(self) -> None:
        if self.citations < 0:
            raise ValueError("citations must be non-negative")
        if self.year is not None and not (1000 <= self.year <= 9999):
            raise ValueError("year must be a 4-digit integer when provided")


def _sorted_clean_pairs(items: List[Tuple[str, int]]) -> List[Tuple[str, int]]:
    cleaned: List[Tuple[str, int]] = []
    for key, value in items:
        name = str(key).strip()
        count = int(value)
        if name and count >= 0:
            cleaned.append((name, count))
    return sorted(cleaned, key=lambda x: (-x[1], x[0].lower()))


def _clean_count_dict(data: Mapping[str, int]) -> Dict[str, int]:
    cleaned: Dict[str, int] = {}
    for key, value in data.items():
        name = str(key).strip()
        count = int(value)
        if name and count >= 0:
            cleaned[name] = count
    return dict(sorted(cleaned.items(), key=lambda x: (-x[1], x[0].lower())))


def _clean_nested_count_dict(data: Mapping[str, Mapping[str, int]]) -> Dict[str, Dict[str, int]]:
    cleaned: Dict[str, Dict[str, int]] = {}
    for outer_key, inner in data.items():
        outer = str(outer_key).strip()
        if not outer:
            continue
        cleaned_inner = _clean_count_dict(inner)
        if cleaned_inner:
            cleaned[outer] = cleaned_inner
    return cleaned


@dataclass(frozen=True)
class AnalyticsSummary:
    total_papers: int
    papers_last_30_days: int
    top_authors: List[Tuple[str, int]] = field(default_factory=list)
    top_keywords: List[Tuple[str, int]] = field(default_factory=list)
    monthly_counts: Dict[str, int] = field(default_factory=dict)
    trend_status: str = "Stable"

    # Extended metrics
    avg_citations: float = 0.0
    max_citations: int = 0
    year_distribution: Dict[str, int] = field(default_factory=dict)
    field_distribution: Dict[str, int] = field(default_factory=dict)
    subtopic_distribution: Dict[str, int] = field(default_factory=dict)
    venue_distribution: Dict[str, int] = field(default_factory=dict)
    source_distribution: Dict[str, int] = field(default_factory=dict)
    year_subtopic_trends: Dict[str, Dict[str, int]] = field(default_factory=dict)
    top_subtopics: List[Tuple[str, int]] = field(default_factory=list)
    top_author_impact: List[TopAuthorImpact] = field(default_factory=list)
    top_cited_papers: List[TopCitedPaper] = field(default_factory=list)
    llm_insight: str = ""

    def __post_init__(self) -> None:
        if self.total_papers < 0:
            raise ValueError("total_papers must be non-negative")
        if self.papers_last_30_days < 0:
            raise ValueError("papers_last_30_days must be non-negative")
        if self.papers_last_30_days > self.total_papers:
            raise ValueError("papers_last_30_days cannot exceed total_papers")
        if self.avg_citations < 0:
            raise ValueError("avg_citations must be non-negative")
        if self.max_citations < 0:
            raise ValueError("max_citations must be non-negative")
        if not isinstance(self.trend_status, str) or not self.trend_status.strip():
            raise ValueError("trend_status must be a non-empty string")

    @property
    def is_empty(self) -> bool:
        return self.total_papers == 0

    @property
    def recent_ratio(self) -> float:
        return (self.papers_last_30_days / self.total_papers) if self.total_papers else 0.0

    @property
    def has_llm_insight(self) -> bool:
        return bool(self.llm_insight.strip())

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AnalyticsSummary":
        def parse_pairs(values: Any) -> List[Tuple[str, int]]:
            if not values:
                return []
            pairs: List[Tuple[str, int]] = []
            for item in values:
                if isinstance(item, (list, tuple)) and len(item) == 2:
                    pairs.append((str(item[0]), int(item[1])))
            return _sorted_clean_pairs(pairs)

        def parse_author_impact(values: Any) -> List[TopAuthorImpact]:
            if not values:
                return []
            parsed: List[TopAuthorImpact] = []
            for item in values:
                if isinstance(item, TopAuthorImpact):
                    parsed.append(item)
                elif isinstance(item, Mapping):
                    parsed.append(
                        TopAuthorImpact(
                            author=str(item.get("author", "")),
                            papers=int(item.get("papers", 0)),
                            citations=int(item.get("citations", 0)),
                            avg_citations=float(item.get("avg_citations", 0.0)),
                        )
                    )
            return parsed

        def parse_top_cited_papers(values: Any) -> List[TopCitedPaper]:
            if not values:
                return []
            parsed: List[TopCitedPaper] = []
            for item in values:
                if isinstance(item, TopCitedPaper):
                    parsed.append(item)
                elif isinstance(item, Mapping):
                    raw_year = item.get("year")
                    year = int(raw_year) if raw_year not in (None, "", "null") else None
                    parsed.append(
                        TopCitedPaper(
                            title=str(item.get("title", "")),
                            citations=int(item.get("citations", 0)),
                            url=str(item.get("url", "")),
                            year=year,
                        )
                    )
            return parsed

        return cls(
            total_papers=int(data.get("total_papers", 0)),
            papers_last_30_days=int(data.get("papers_last_30_days", 0)),
            top_authors=parse_pairs(data.get("top_authors")),
            top_keywords=parse_pairs(data.get("top_keywords")),
            monthly_counts=_clean_count_dict(data.get("monthly_counts", {}) or {}),
            trend_status=str(data.get("trend_status", "Stable")).strip() or "Stable",
            avg_citations=float(data.get("avg_citations", 0.0)),
            max_citations=int(data.get("max_citations", 0)),
            year_distribution=_clean_count_dict(data.get("year_distribution", {}) or {}),
            field_distribution=_clean_count_dict(data.get("field_distribution", {}) or {}),
            subtopic_distribution=_clean_count_dict(data.get("subtopic_distribution", {}) or {}),
            venue_distribution=_clean_count_dict(data.get("venue_distribution", {}) or {}),
            source_distribution=_clean_count_dict(data.get("source_distribution", {}) or {}),
            year_subtopic_trends=_clean_nested_count_dict(data.get("year_subtopic_trends", {}) or {}),
            top_subtopics=parse_pairs(data.get("top_subtopics")),
            top_author_impact=parse_author_impact(data.get("top_author_impact")),
            top_cited_papers=parse_top_cited_papers(data.get("top_cited_papers")),
            llm_insight=str(data.get("llm_insight", "")),
        )
