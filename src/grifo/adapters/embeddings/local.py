"""Embeddings computed on this machine with sentence-transformers.

The model is a setting. On a busy CPU-only server use a small model
(intfloat/multilingual-e5-small, ~2 chunks/s here); on a GPU, BAAI/bge-m3 in half precision.
"""

from collections.abc import Sequence

# Models trained with instruction prefixes; any other model gets the text as is.
_PREFIXES = {"intfloat/multilingual-e5": ("query: ", "passage: ")}


class LocalEmbedder:
    def __init__(
        self, model_name: str, device: str = "auto", threads: int = 0, batch_size: int = 16
    ) -> None:
        # Imported here so commands that never embed do not pay torch's startup time.
        import torch
        from sentence_transformers import SentenceTransformer

        if threads:
            torch.set_num_threads(threads)  # on a shared CPU, ~8 beats all cores
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self._model = SentenceTransformer(model_name, device=device)
        if device == "cuda":
            self._model.half()  # ~2x faster on GPU, same rankings
        self.model_name = model_name
        self.dimensions: int = self._model.get_sentence_embedding_dimension() or 0
        self._batch_size = batch_size
        self.query_prefix, self.passage_prefix = next(
            (p for name, p in _PREFIXES.items() if model_name.startswith(name)), ("", "")
        )

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return self._encode([self.passage_prefix + t for t in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._encode([self.query_prefix + text])[0]

    def _encode(self, texts: list[str]) -> list[list[float]]:
        vectors = self._model.encode(
            texts, batch_size=self._batch_size, normalize_embeddings=True, convert_to_numpy=True
        )
        return [[float(x) for x in v] for v in vectors]
