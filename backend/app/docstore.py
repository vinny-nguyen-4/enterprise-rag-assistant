"""NoSQL document store (TinyDB, a JSON document database) for document metadata, query logs and feedback."""
from __future__ import annotations

import time
from pathlib import Path

from tinydb import Query, TinyDB
from tinydb.storages import MemoryStorage


class DocStore:
    def __init__(self, path: Path | None = None) -> None:
        if path is None:
            self.db = TinyDB(storage=MemoryStorage)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            self.db = TinyDB(path)
        self.documents = self.db.table("documents")
        self.queries = self.db.table("queries")
        self.feedback = self.db.table("feedback")

    def upsert_document(self, doc_id: str, title: str, sections: int, trusted: bool) -> None:
        self.documents.upsert(
            {"doc_id": doc_id, "title": title, "sections": sections, "trusted": trusted},
            Query().doc_id == doc_id,
        )

    def list_documents(self) -> list[dict]:
        return sorted(self.documents.all(), key=lambda d: d["doc_id"])

    def log_query(self, record: dict) -> int:
        return self.queries.insert({**record, "ts": time.time()})

    def add_feedback(self, query_id: int, helpful: bool, comment: str = "") -> int:
        return self.feedback.insert({"query_id": query_id, "helpful": helpful, "comment": comment, "ts": time.time()})

    def stats(self) -> dict:
        logs = self.queries.all()
        votes = self.feedback.all()
        return {
            "queries": len(logs),
            "refused": sum(1 for q in logs if q.get("status") == "refused"),
            "blocked": sum(1 for q in logs if q.get("status") == "blocked"),
            "feedback": len(votes),
            "helpful_rate": round(sum(v["helpful"] for v in votes) / len(votes), 3) if votes else None,
        }
