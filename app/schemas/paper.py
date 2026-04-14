from dataclasses import dataclass, field, asdict
from typing import List, Dict, Any


@dataclass
class Paper:
    id: str
    title: str
    abstract: str
    authors: List[str]
    published_date: str
    source: str
    url: str

    citations: int = 0
    influential_score: float = 0.0
    keywords: List[str] = field(default_factory=list)
    institution_names: List[str] = field(default_factory=list)
    topic_tags: List[str] = field(default_factory=list)

    # Added for hybrid search — semantic keyword overlap score (0-1)
    semantic_score: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)