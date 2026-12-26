"""Embedding helpers. Real embedders live in app/providers.py; HashEmbedder is for tests and offline mode."""
import hashlib
import math
import re

TOKEN_RE = re.compile(r"[a-z0-9]+")


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


class HashEmbedder:
    """Bag-of-words hashed into a fixed vector. Crude, but deterministic and dependency-free."""

    def __init__(self, dim: int = 512):
        self.dim = dim
        self.name = f"hash:{dim}"

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for text in texts:
            vec = [0.0] * self.dim
            for tok in TOKEN_RE.findall(text.lower()):
                h = int(hashlib.md5(tok.encode()).hexdigest()[:8], 16)
                vec[h % self.dim] += 1.0 if (h >> 31) & 1 else -1.0
            out.append(vec)
        return out




def embed_pending(session, embedder, batch: int = 32) -> int:
    """Embed any claims or chunks that have no vector from the current embedder."""
    from app.models import Chunk, Claim

    count = 0
    for model, text_attr in ((Chunk, "text"), (Claim, "text")):
        rows = [r for r in session.query(model).all() if r.embed_model != embedder.name or not r.embedding]
        for i in range(0, len(rows), batch):
            part = rows[i : i + batch]
            vectors = embedder.embed([getattr(r, text_attr) for r in part])
            for row, vec in zip(part, vectors):
                row.embedding = vec
                row.embed_model = embedder.name
            count += len(part)
            session.commit()  # don't hold the write lock while the next batch is embedded
    return count
