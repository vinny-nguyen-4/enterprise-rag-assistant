"""Loads markdown documents and splits them into section-level chunks."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    doc_id: str
    title: str
    section: str
    text: str
    trusted: bool  # False for third-party uploads that nobody at the company reviewed

    def as_payload(self) -> dict:
        return {
            "chunk_id": self.chunk_id,
            "doc_id": self.doc_id,
            "title": self.title,
            "section": self.section,
            "text": self.text,
            "trusted": self.trusted,
        }


UNTRUSTED_MARKERS = ("uploaded by a third-party", "not reviewed by")


def chunk_document(doc_id: str, markdown: str) -> list[Chunk]:
    """One chunk per '## ' section, each prefixed with the document title so it stands on its own."""
    lines = markdown.strip().splitlines()
    title = lines[0].lstrip("# ").strip() if lines and lines[0].startswith("#") else doc_id
    trusted = not any(m in markdown.lower() for m in UNTRUSTED_MARKERS)
    parts = re.split(r"^## ", markdown, flags=re.MULTILINE)
    chunks: list[Chunk] = []
    for n, part in enumerate(parts[1:], start=1):
        section, _, body = part.partition("\n")
        body = " ".join(body.split())
        if not body:
            continue
        text = f"{title} - {section.strip()}: {body}"
        chunks.append(Chunk(f"{doc_id}#{n}", doc_id, title, section.strip(), text, trusted))
    return chunks


def load_corpus(docs_dir: Path) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(docs_dir.glob("*.md")):
        chunks.extend(chunk_document(path.stem, path.read_text(encoding="utf-8")))
    return chunks
