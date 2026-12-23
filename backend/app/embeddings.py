"""Turns text into vectors.

The default embedder is TF-IDF over word and bigram features, fitted on the corpus.
It runs fully offline and needs no API key, which keeps tests and CI deterministic.
Anything with the same `fit` / `embed` methods (for example a hosted embedding model)
can replace it without touching the rest of the pipeline.
"""
from __future__ import annotations

from typing import Protocol

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from .guardrails import tokenize


class Embedder(Protocol):
    dim: int

    def fit(self, texts: list[str]) -> "Embedder": ...

    def embed(self, texts: list[str]) -> np.ndarray: ...


class TfidfEmbedder:
    def __init__(self, max_features: int = 2048) -> None:
        self._vectorizer = TfidfVectorizer(
            tokenizer=tokenize, lowercase=False, token_pattern=None,
            ngram_range=(1, 2), sublinear_tf=True, max_features=max_features,
        )
        self.dim = 0

    def fit(self, texts: list[str]) -> "TfidfEmbedder":
        self._vectorizer.fit(texts)
        self.dim = len(self._vectorizer.vocabulary_)
        return self

    def embed(self, texts: list[str]) -> np.ndarray:
        # TfidfVectorizer already L2-normalizes rows, so cosine similarity = dot product.
        return self._vectorizer.transform(texts).toarray().astype(np.float32)
