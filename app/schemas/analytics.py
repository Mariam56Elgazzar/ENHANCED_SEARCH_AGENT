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

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)