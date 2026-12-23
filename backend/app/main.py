"""FastAPI service: REST API under /api, the built React app at /."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .agent import Agent
from .config import ROOT, get_settings
from .docstore import DocStore
from .llm import build_answerer


class AskRequest(BaseModel):
    question: str = Field(..., max_length=2000)


class FeedbackRequest(BaseModel):
    query_id: int
    helpful: bool
    comment: str = Field("", max_length=500)


def create_app(agent: Agent | None = None) -> FastAPI:
    state: dict = {}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if agent is not None:
            state["agent"] = agent
        else:
            s = get_settings()
            state["agent"] = Agent(s, build_answerer(s.anthropic_api_key, s.model), DocStore(s.docstore_path))
        if not state["agent"].chunks:
            state["agent"].index()
        yield

    app = FastAPI(title="Enterprise RAG Assistant", version="1.0.0", lifespan=lifespan)

    @app.get("/api/health")
    def health() -> dict:
        a: Agent = state["agent"]
        return {"status": "ok", "chunks": a.store.count(), "answerer": a.answerer.name}

    @app.post("/api/ask")
    def ask(req: AskRequest) -> dict:
        return state["agent"].ask(req.question).to_dict()

    @app.get("/api/documents")
    def documents() -> list[dict]:
        return state["agent"].docstore.list_documents()

    @app.post("/api/feedback")
    def feedback(req: FeedbackRequest) -> dict:
        store: DocStore = state["agent"].docstore
        if not store.queries.contains(doc_id=req.query_id):
            raise HTTPException(404, "unknown query_id")
        return {"feedback_id": store.add_feedback(req.query_id, req.helpful, req.comment)}

    @app.get("/api/metrics")
    def metrics() -> dict:
        return state["agent"].docstore.stats()

    dist = Path(ROOT / "frontend" / "dist")
    if dist.exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/")
        def index() -> FileResponse:
            return FileResponse(dist / "index.html")

    return app


app = create_app()
