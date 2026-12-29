import hashlib
import math
import re


class EmbeddingService:
    def __init__(self, dim: int = 384):
        self.model_name = "lightweight-hash-384"
        self.dim = dim
        print("EmbeddingService initialized (lightweight mode for low-memory deploy).")

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = re.findall(r"[a-zA-Z0-9]+", text.lower())
        if not tokens:
            return vec

        for token in tokens:
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "big") % self.dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0:
            vec = [v / norm for v in vec]
        return vec

    def generate_embedding(self, text):
        if not text or not text.strip():
            raise ValueError("Text cannot be empty.")
        return self._embed_one(text)

    def generate_embeddings(self, texts):
        if not texts:
            return []
        return [self._embed_one(t) if t and t.strip() else [0.0] * self.dim for t in texts]