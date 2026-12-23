"""The question-answering agent: a fixed pipeline of tool steps, each recorded in a trace.

Steps: input guardrail -> plan (split multi-part questions) -> retrieve per sub-question
-> quarantine injected chunks -> answer -> grounding check -> refuse if unsupported.
The trace (step name, detail, milliseconds) is returned with every answer so the
frontend and logs can show exactly what happened.
"""
from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass, field

from .config import Settings
from .docstore import DocStore
from .embeddings import Embedder, TfidfEmbedder
from .guardrails import check_query, filter_hits, grounding_score, redact_pii
from .ingest import Chunk, load_corpus
from .llm import REFUSAL, Answerer, ExtractiveAnswerer
from .vectorstore import VectorStore


@dataclass
class Step:
    name: str
    detail: str
    ms: float


@dataclass
class AgentResult:
    question: str
    status: str  # answered | refused | blocked
    answer: str
    citations: list[dict] = field(default_factory=list)
    quarantined: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    grounding: float | None = None
    trace: list[Step] = field(default_factory=list)
    answerer: str = ""
    query_id: int | None = None

    def to_dict(self) -> dict:
        d = asdict(self)
        d["trace"] = [asdict(s) for s in self.trace]
        return d


def plan(question: str) -> list[str]:
    """Split 'How many PTO days do I get and what is the meal allowance?' into two retrievals."""
    parts = re.split(r"\?\s+|\s+and also\s+|;\s+|\s+and\s+(?=(?:what|how|when|who|which|can|do|does|is|are)\b)",
                     question.strip(), flags=re.IGNORECASE)
    parts = [p.strip(" ?") for p in parts if p and len(p.split()) >= 3]
    return parts or [question]


class Agent:
    def __init__(self, settings: Settings, answerer: Answerer | None = None,
                 docstore: DocStore | None = None, embedder: Embedder | None = None) -> None:
        self.settings = settings
        self.answerer = answerer or ExtractiveAnswerer()
        self.docstore = docstore or DocStore()
        self.embedder = embedder or TfidfEmbedder()
        self.store = VectorStore(settings.collection, settings.qdrant_url)
        self.chunks: list[Chunk] = []

    def index(self) -> int:
        self.chunks = load_corpus(self.settings.docs_dir)
        texts = [c.text for c in self.chunks]
        self.embedder.fit(texts)
        self.store.rebuild(self.chunks, self.embedder.embed(texts))
        by_doc: dict[str, list[Chunk]] = {}
        for c in self.chunks:
            by_doc.setdefault(c.doc_id, []).append(c)
        for doc_id, cs in by_doc.items():
            self.docstore.upsert_document(doc_id, cs[0].title, len(cs), cs[0].trusted)
        return len(self.chunks)

    def ask(self, question: str) -> AgentResult:
        trace: list[Step] = []

        def step(name: str, detail: str, t0: float) -> None:
            trace.append(Step(name, detail, round((time.perf_counter() - t0) * 1000, 2)))

        t = time.perf_counter()
        guard = check_query(question)
        step("input_guardrail", "blocked: " + ", ".join(guard.reasons) if guard.blocked else "passed", t)
        if guard.blocked:
            return self._finish(AgentResult(question, "blocked",
                                            "I can't help with that request.", trace=trace))

        t = time.perf_counter()
        sub_questions = plan(question)
        step("plan", f"{len(sub_questions)} sub-question(s): " + " | ".join(sub_questions), t)

        t = time.perf_counter()
        groups = []
        for sq in sub_questions:
            found = self.store.search(self.embedder.embed([sq])[0], self.settings.top_k)
            groups.append((sq, [h for h in found if h.score >= self.settings.min_score]))
        total = sum(len(g) for _, g in groups)
        step("retrieve", f"{total} chunk(s) above score {self.settings.min_score}", t)

        t = time.perf_counter()
        quarantined: list[str] = []
        clean_groups = []
        for sq, group in groups:
            kept, dropped = filter_hits(group)
            quarantined += [c for c in dropped if c not in quarantined]
            clean_groups.append((sq, kept))
        hits, seen = [], set()
        for _, group in clean_groups:
            for h in group:
                if h.payload["chunk_id"] not in seen:
                    hits.append(h)
                    seen.add(h.payload["chunk_id"])
        step("retrieval_guardrail", f"quarantined {quarantined}" if quarantined else "no injected chunks", t)

        if not hits:
            return self._finish(AgentResult(question, "refused", REFUSAL, quarantined=quarantined, trace=trace))

        t = time.perf_counter()
        answer = self.answerer.answer_groups(question, clean_groups)
        step("answer", f"{self.answerer.name} answerer", t)

        t = time.perf_counter()
        score = grounding_score(answer, [h.payload["text"] for h in hits])
        step("grounding_check", f"grounding {score:.2f}", t)

        if answer.strip() == REFUSAL or score < 0.5:
            return self._finish(AgentResult(question, "refused", REFUSAL, quarantined=quarantined,
                                            grounding=score, trace=trace))

        cited = set(re.findall(r"\[([\w-]+#\d+)\]", answer))
        citations = [
            {"chunk_id": h.payload["chunk_id"], "title": h.payload["title"], "section": h.payload["section"],
             "score": round(h.score, 3)}
            for h in hits if h.payload["chunk_id"] in cited
        ]
        warnings = [
            f"{h.payload['title']} is an unreviewed third-party upload; confirm with the policy owner."
            for h in hits if h.payload["chunk_id"] in cited and not h.payload.get("trusted", True)
        ]
        return self._finish(AgentResult(question, "answered", answer, citations, quarantined, warnings,
                                        round(score, 3), trace))

    def _finish(self, result: AgentResult) -> AgentResult:
        result.answerer = self.answerer.name
        result.query_id = self.docstore.log_query({
            "question": redact_pii(result.question),
            "status": result.status,
            "citations": [c["chunk_id"] for c in result.citations],
            "quarantined": result.quarantined,
            "latency_ms": round(sum(s.ms for s in result.trace), 2),
        })
        return result
