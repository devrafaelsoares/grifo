from dataclasses import replace

from grifo.domain.chunking import Chunk
from grifo.use_cases.index_pending import index_pending
from tests.test_chunking import ACT


class FakeChunks:
    def __init__(self, acts):
        self.pending_acts = list(enumerate(acts))
        self.stored: dict[int, list[Chunk]] = {}
        self.vectors: dict[tuple[int, int], list[float]] = {}

    def acts_to_chunk(self, limit):
        return [(i, a) for i, a in self.pending_acts if i not in self.stored][:limit]

    def replace_many(self, acts):
        for act_id, _, chunks in acts:
            self.stored[act_id] = list(chunks)

    def chunks_to_embed(self, model, limit):
        pending = [
            ((act_id, c.ordinal), f"{c.context}\n\n{c.text}")
            for act_id, chunks in self.stored.items()
            for c in chunks
            if (act_id, c.ordinal) not in self.vectors
        ]
        return pending[:limit]

    def set_embeddings(self, model, vectors):
        self.vectors.update(vectors)


class FakeEmbedder:
    model_name = "fake"

    def __init__(self):
        self.calls = []

    def embed(self, texts):
        self.calls.append(len(texts))
        return [[float(len(t))] for t in texts]


def test_chunks_every_pending_act_then_embeds_every_chunk_in_batches():
    acts = [replace(ACT, inlabs_id=str(i)) for i in range(5)]
    repo, embedder = FakeChunks(acts), FakeEmbedder()

    stats = index_pending(repo, embedder, batch_size=2)

    assert stats == (5, 5)
    assert sorted(repo.stored) == [0, 1, 2, 3, 4]
    assert len(repo.vectors) == 5
    assert embedder.calls == [2, 2, 1]


def test_stops_embedding_after_the_limit():
    acts = [replace(ACT, inlabs_id=str(i)) for i in range(5)]
    repo = FakeChunks(acts)

    stats = index_pending(repo, FakeEmbedder(), batch_size=2, max_chunks=3)

    assert stats == (5, 4)  # whole batches: stops at the first batch past the limit
