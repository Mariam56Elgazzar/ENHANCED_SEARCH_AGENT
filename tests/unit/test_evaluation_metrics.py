import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.evaluation.metrics import (
    precision_at_k,
    ndcg_at_k,
    mean_reciprocal_rank,
    source_diversity_count,
)


def test_precision_at_k():
    rel = {"a", "b"}
    assert precision_at_k(["a", "c", "b", "d"], rel, k=2) == 0.5


def test_ndcg_at_k():
    rel = {"p1": 1.0, "p2": 0.5}
    assert ndcg_at_k(["p1", "p3", "p2"], rel, k=3) > 0.0


def test_mrr():
    assert mean_reciprocal_rank(["x", "y", "z"], lambda s: s == "y") == 0.5


def test_source_diversity():
    class P:
        def __init__(self, s):
            self.source = s

    ranked = [P("arxiv"), P("openalex"), P("arxiv,openalex")]
    assert source_diversity_count(ranked, k=3) >= 2
