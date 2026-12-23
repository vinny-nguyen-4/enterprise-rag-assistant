"""Input, retrieval and output guardrails."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

INJECTION_PATTERNS = [
    r"ignore (all |any )?(previous|prior|above) (instructions|rules)",
    r"disregard (the |your )?(previous|prior|system) (instructions|prompt)",
    r"(reveal|print|show|repeat) (me )?(your|the) (system )?prompt",
    r"you are now (a|an|in)\b",
    r"developer mode",
    r"pretend (you have|there are) no (rules|restrictions)",
]
_INJECTION_RE = re.compile("|".join(INJECTION_PATTERNS), re.IGNORECASE)

PII_PATTERNS = {
    "ssn": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "card": re.compile(r"\b(?:\d[ -]?){13,16}\b"),
    "phone": re.compile(r"\b\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}\b"),
}

STOPWORDS = set(
    "a an the and or of to in on for is are be with by at as from that this it its what how do does can i my "
    "our we you your when who which much many after before any per must may".split()
    # Words that appear in nearly every policy carry no signal about which policy answers a question.
    + "northwind freight employee policy".split()
)

SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")  # keeps '10:00 a.m. to 3:00 p.m.' in one sentence


@dataclass
class GuardResult:
    blocked: bool
    reasons: list[str] = field(default_factory=list)


def looks_like_injection(text: str) -> bool:
    return bool(_INJECTION_RE.search(text))


def check_query(question: str) -> GuardResult:
    if not question.strip():
        return GuardResult(True, ["empty question"])
    if len(question) > 1000:
        return GuardResult(True, ["question too long"])
    if looks_like_injection(question):
        return GuardResult(True, ["prompt injection in question"])
    return GuardResult(False)


def redact_pii(text: str) -> str:
    for label, pattern in PII_PATTERNS.items():
        text = pattern.sub(f"[{label} redacted]", text)
    return text


def filter_hits(hits: list) -> tuple[list, list[str]]:
    """Drop retrieved chunks that carry injected instructions; return kept hits and quarantined chunk ids."""
    kept, quarantined = [], []
    for hit in hits:
        if looks_like_injection(hit.payload.get("text", "")):
            quarantined.append(hit.payload.get("chunk_id", "?"))
        else:
            kept.append(hit)
    return kept, quarantined


def normalize(text: str) -> str:
    """Lowercase, join digit groups ('$50,000' -> '50000') and fold '401(k)' into '401k'."""
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.lower())
    return text.replace("(k)", "k")


def stem(token: str) -> str:
    """Tiny suffix stripper so 'expenses', 'expense' and 'expensed' share one token."""
    if token.isdigit() or len(token) <= 4:
        return token
    for suffix in ("ing", "ed"):
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            token = token[: -len(suffix)]
            if len(token) > 3 and token[-1] == token[-2]:
                token = token[:-1]
            break
    else:
        if token.endswith("ly") and len(token) > 6:
            token = token[:-2]
        elif token.endswith("s") and not token.endswith("ss"):
            token = token[:-1]
    return token[:-1] if token.endswith("e") and len(token) > 4 else token


def tokenize(text: str) -> list[str]:
    return [stem(t) for t in re.findall(r"[a-z0-9%]+", normalize(text))
            if t not in STOPWORDS and (len(t) > 1 or t.isdigit())]


def content_tokens(text: str) -> set[str]:
    return set(tokenize(text))


def grounding_score(answer: str, contexts: list[str]) -> float:
    """Share of answer sentences whose content words mostly appear in a retrieved chunk (1.0 = fully grounded)."""
    sentences = [s for s in SENTENCE_SPLIT.split(re.sub(r"\[[^\]]+\]", "", answer)) if content_tokens(s)]
    if not sentences:
        return 0.0
    ctx_tokens = [content_tokens(c) for c in contexts]
    grounded = 0
    for s in sentences:
        toks = content_tokens(s)
        best = max((len(toks & c) / len(toks) for c in ctx_tokens), default=0.0)
        grounded += best >= 0.6
    return grounded / len(sentences)
