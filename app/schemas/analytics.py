from dataclasses import dataclass, field, asdict
from typing import List, Tuple, Dict, Any


@dataclass
class AnalyticsSummary:
    total_papers: int
    papers_last_30_days: int
    top_authors: List[Tuple[str, int]] = field(default_factory=list)
    top_keywords: List[Tuple[str, int]] = field(default_factory=list)
    monthly_counts: Dict[str, int] = field(default_factory=dict)
    trend_status: str = "Stable"

    # ── Extended metrics (added for richer Insights page) ────────────────────
    avg_citations: float = 0.0
    max_citations: int = 0
    year_distribution: Dict[str, int] = field(default_factory=dict)   # year → count
    field_distribution: Dict[str, int] = field(default_factory=dict)  # field → count
    top_cited_papers: List[Dict[str, Any]] = field(default_factory=list)  # [{title, citations, url, year}]
    llm_insight: str = ""   # LLM-generated insight paragraph

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)