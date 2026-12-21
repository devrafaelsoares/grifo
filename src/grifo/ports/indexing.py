from collections.abc import Sequence
from typing import Protocol

from grifo.domain.act import Act
from grifo.domain.chunking import Chunk


class ChunkRepository(Protocol):
    def acts_to_chunk(self, limit: int) -> list[tuple[int, Act]]: ...
    def replace(self, act_id: int, act_hash: str, chunks: Sequence[Chunk]) -> None: ...
    def chunks_to_embed(self, model: str, limit: int) -> list[tuple[int, str]]: ...
    def set_embeddings(
        self, model: str, vectors: Sequence[tuple[int, Sequence[float]]]
    ) -> None: ...


class Embedder(Protocol):
    model_name: str

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """One normalized vector per document text."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """A normalized vector for a search query (some models embed queries differently)."""
        ...
