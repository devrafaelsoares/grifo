from datetime import date

from grifo.ports.indexing import Embedder
from grifo.ports.search import ActSearch, Hit


def search(
    index: ActSearch, embedder: Embedder, query: str, limit: int = 10, since: date | None = None
) -> list[Hit]:
    """Acts about the query, best first."""
    return index.hybrid(query, embedder.embed_query(query), embedder.model_name, limit, since)
