from collections.abc import Callable

from grifo.domain.chunking import split_act
from grifo.ports.indexing import ChunkRepository, Embedder


def index_pending(
    repo: ChunkRepository,
    embedder: Embedder,
    batch_size: int = 32,
    max_chunks: int | None = None,
    progress: Callable[[int], None] = lambda done: None,
) -> tuple[int, int]:
    """Chunk every act not chunked yet (or changed), then embed pending chunks, newest first.

    Returns (acts chunked, chunks embedded). max_chunks caps the slow part, embedding, so a
    first run can do the recent days and the rest can follow later.
    """
    acts_done = 0
    while batch := repo.acts_to_chunk(limit=500):
        for act_id, act in batch:
            repo.replace(act_id, act.content_hash, split_act(act))
        acts_done += len(batch)

    embedded = 0
    while (max_chunks is None or embedded < max_chunks) and (
        pending := repo.chunks_to_embed(embedder.model_name, limit=batch_size)
    ):
        vectors = embedder.embed([text for _, text in pending])
        repo.set_embeddings(
            embedder.model_name,
            [(chunk_id, v) for (chunk_id, _), v in zip(pending, vectors, strict=True)],
        )
        embedded += len(pending)
        progress(embedded)
    return acts_done, embedded
