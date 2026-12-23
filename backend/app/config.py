"""Settings, read from environment variables so the same code runs locally, in tests and in Docker."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    docs_dir: Path = field(default_factory=lambda: Path(os.getenv("DOCS_DIR", ROOT / "data" / "docs")))
    # Empty QDRANT_URL means an in-process Qdrant (no server needed). Docker Compose sets it to the Qdrant service.
    qdrant_url: str = field(default_factory=lambda: os.getenv("QDRANT_URL", ""))
    collection: str = field(default_factory=lambda: os.getenv("QDRANT_COLLECTION", "policies"))
    docstore_path: Path = field(default_factory=lambda: Path(os.getenv("DOCSTORE_PATH", ROOT / "data" / "docstore.json")))
    top_k: int = field(default_factory=lambda: int(os.getenv("TOP_K", "3")))
    # Below this cosine similarity the assistant refuses instead of guessing.
    min_score: float = field(default_factory=lambda: float(os.getenv("MIN_SCORE", "0.12")))
    anthropic_api_key: str = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", ""))
    model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "claude-sonnet-4-5"))


def get_settings() -> Settings:
    return Settings()
