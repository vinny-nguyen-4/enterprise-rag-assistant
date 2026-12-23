"""Qdrant vector database wrapper: in-process for tests, a Qdrant server in Docker Compose."""
from __future__ import annotations

from dataclasses import dataclass

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from .ingest import Chunk


@dataclass(frozen=True)
class Hit:
    score: float
    payload: dict


class VectorStore:
    def __init__(self, collection: str, url: str = "") -> None:
        self.collection = collection
        self.client = QdrantClient(url=url) if url else QdrantClient(location=":memory:")

    def rebuild(self, chunks: list[Chunk], vectors) -> None:
        if self.client.collection_exists(self.collection):
            self.client.delete_collection(self.collection)
        self.client.create_collection(
            self.collection, vectors_config=VectorParams(size=vectors.shape[1], distance=Distance.COSINE)
        )
        points = [
            PointStruct(id=i, vector=vec.tolist(), payload=chunk.as_payload())
            for i, (chunk, vec) in enumerate(zip(chunks, vectors))
        ]
        self.client.upsert(self.collection, points=points, wait=True)

    def search(self, vector, k: int) -> list[Hit]:
        result = self.client.query_points(self.collection, query=vector.tolist(), limit=k, with_payload=True)
        return [Hit(score=float(p.score), payload=dict(p.payload or {})) for p in result.points]

    def count(self) -> int:
        return self.client.count(self.collection).count
