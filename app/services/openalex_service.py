"""
OpenAlex Service
  - search_papers(): returns normalised Paper objects from OpenAlex concept/keyword search
  - search_works(): legacy raw dict search (unchanged)
"""
import sys
import requests
from app.schemas.paper import Paper


class OpenAlexService:
    BASE_URL = "https://api.openalex.org"

    # ------------------------------------------------------------------
    # Search  →  list[Paper]
    # ------------------------------------------------------------------

    def search_papers(self, query: str, per_page: int = 10) -> list:
        """Full search: returns normalised Paper objects from OpenAlex."""
        raw = self._fetch_works(query, per_page)
        papers = []
        for item in raw:
            p = self._normalize(item)
            if p:
                papers.append(p)
        return papers

    # ------------------------------------------------------------------
    # Legacy raw search (kept for backward compatibility)
    # ------------------------------------------------------------------

    def search_works(self, query: str, per_page: int = 10) -> list:
        return self._fetch_works(query, per_page)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _fetch_works(self, query: str, per_page: int) -> list:
        url = f"{self.BASE_URL}/works"
        params = {
            "search": query,
            "per-page": per_page,
            "select": "id,title,abstract_inverted_index,authorships,publication_year,cited_by_count,primary_location,concepts,doi",
        }
        try:
            response = requests.get(url, params=params, timeout=20)
            response.raise_for_status()
            return response.json().get("results", [])
        except Exception as e:
            print(f"[OpenAlexService] API request failed: {e}", file=sys.stderr)
            return []

    def _normalize(self, item: dict) -> Paper | None:
        title = (item.get("title") or "").strip()
        if not title:
            return None

        paper_id = item.get("id", "").split("/")[-1]
        abstract = self._reconstruct_abstract(item.get("abstract_inverted_index"))
        authors = [
            a.get("author", {}).get("display_name", "")
            for a in (item.get("authorships") or [])
        ]
        year = item.get("publication_year")
        published_date = f"{year}-01-01" if year else ""
        citations = item.get("cited_by_count") or 0

        # topics / concepts
        concepts = [c.get("display_name", "") for c in (item.get("concepts") or [])[:8]]

        # DOI → URL
        doi = item.get("doi")
        location = item.get("primary_location") or {}
        url = doi or location.get("landing_page_url") or f"https://openalex.org/{paper_id}"

        return Paper(
            id=paper_id,
            title=title,
            abstract=abstract,
            authors=authors,
            published_date=published_date,
            source="openalex",
            url=url,
            citations=citations,
            influential_score=0.0,
            keywords=[],
            institution_names=[],
            topic_tags=concepts,
        )

    @staticmethod
    def _reconstruct_abstract(inverted_index: dict | None) -> str:
        """OpenAlex stores abstracts as an inverted index {word: [positions]}."""
        if not inverted_index:
            return ""
        try:
            word_positions = []
            for word, positions in inverted_index.items():
                for pos in positions:
                    word_positions.append((pos, word))
            word_positions.sort(key=lambda x: x[0])
            return " ".join(w for _, w in word_positions)
        except Exception:
            return ""