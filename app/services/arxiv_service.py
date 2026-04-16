#query -> arXiv API -> raw results -> normalize -> return list[Paper]
import itertools
import arxiv
from app.schemas.paper import Paper


class ArxivService:
    def __init__(self):
        self.client = arxiv.Client()

    def search_papers(self, query: str, page: int = 1, per_page: int = 10, sort_by: str = "relevance"):
        offset = (page - 1) * per_page

        sort_mapping = {
            "relevance": arxiv.SortCriterion.Relevance,
            "submittedDate": arxiv.SortCriterion.SubmittedDate,
            "lastUpdatedDate": arxiv.SortCriterion.LastUpdatedDate,
        }

        search = arxiv.Search(
            query=query,
            max_results=offset + per_page,
            sort_by=sort_mapping.get(sort_by, arxiv.SortCriterion.Relevance)
        )

        results = []
        try:
            generator = self.client.results(search)
            for result in itertools.islice(generator, offset, offset + per_page):
                results.append(self._normalize_result(result))
        except Exception as e:
            import sys
            print(f"[ArxivService] API request failed: {e}", file=sys.stderr)
            
        return results

    def _normalize_result(self, result) -> Paper:
        return Paper(
            id=result.entry_id.split("/")[-1],
            title=result.title,
            abstract=result.summary.replace("\n", " "),
            authors=[author.name for author in result.authors],
            published_date=result.published.date().isoformat(),
            source="arxiv",
            url=result.pdf_url or result.entry_id,
            citations=0,
            influential_score=0.0,
            keywords=[],
            institution_names=[],
            topic_tags=[]
        )