"""Hybrid retrieval (RAG) over the scheme library.

Retrieval is implemented with a hashed bag-of-words embedding plus keyword
overlap.  It is dependency-free, deterministic, works offline and is fast for
the curated library size.  `SchemeRetriever` exposes a small interface so a
dense embedding provider (OpenAI, BGE, sentence-transformers) can be dropped in
for production without touching the agents.
"""
from __future__ import annotations

import hashlib
import math
import re
from collections import Counter

from flask import current_app

TOKEN_RE = re.compile(r"[a-z0-9]+")
STOPWORDS = {
    "the", "and", "for", "with", "from", "this", "that", "are", "was", "were",
    "has", "have", "had", "will", "can", "may", "any", "all", "you", "your",
    "our", "their", "his", "her", "its", "about", "into", "under", "over",
    "which", "what", "who", "whom", "how", "when", "where", "why", "of", "to",
    "in", "on", "at", "by", "as", "is", "be", "or", "an", "a", "it", "me",
    "my", "we", "us", "they", "them", "there", "these", "those", "am", "do",
    "does", "did", "if", "not", "no", "yes", "please", "tell", "give", "show",
    "want", "need", "like", "know", "get", "help", "scheme", "schemes",
}

SYNONYMS = {
    "farmer": ["agriculture", "kisan", "crop", "land", "farming"],
    "kisan": ["farmer", "agriculture"],
    "student": ["education", "scholarship", "college", "school", "study"],
    "scholarship": ["education", "student", "college"],
    "pension": ["social", "security", "elderly", "old", "age"],
    "health": ["hospital", "medical", "insurance", "treatment"],
    "hospital": ["health", "medical", "insurance"],
    "house": ["housing", "home", "awas", "shelter"],
    "housing": ["house", "home", "awas"],
    "loan": ["credit", "mudra", "business", "finance", "enterprise"],
    "business": ["enterprise", "loan", "startup", "entrepreneur", "msme"],
    "woman": ["women", "female", "girl", "mahila"],
    "women": ["woman", "female", "girl", "mahila"],
    "girl": ["women", "female", "girl", "education"],
    "job": ["employment", "skill", "work", "training", "wage"],
    "employment": ["job", "skill", "work", "training", "wage"],
    "food": ["ration", "nutrition", "grain", "pds"],
    "ration": ["food", "grain", "pds"],
    "insurance": ["health", "life", "accident", "cover", "bima"],
    "disability": ["disabled", "handicapped", "divyang"],
    "tamil": ["tamilnadu", "tn"],
    "tamilnadu": ["tamil", "tn"],
}

DOC_BUILDER_FIELDS = (
    "name", "department", "category", "target_beneficiaries", "short_description",
    "benefits", "eligibility_summary", "state",
)


def tokenize(text: str, expand: bool = True) -> list[str]:
    tokens = [t for t in TOKEN_RE.findall((text or "").lower()) if len(t) > 1 and t not in STOPWORDS]
    if not expand:
        return tokens
    expanded = list(tokens)
    for token in tokens:
        for extra in SYNONYMS.get(token, []):
            if extra not in expanded:
                expanded.append(extra)
    return expanded


class HashingEmbedder:
    """Signed hashing vectorizer with sublinear term frequency and L2 norm."""

    name = "hashing-tfidf"

    def __init__(self, dimensions: int = 768) -> None:
        self.dimensions = dimensions

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dimensions
        tokens = tokenize(text)
        if not tokens:
            return vec
        counts = Counter(tokens)
        for token, count in counts.items():
            digest = int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16)
            index = digest % self.dimensions
            sign = 1.0 if (digest >> 20) % 2 == 0 else -1.0
            weight = 1.0 + math.log(count)
            if len(token) > 10:
                weight += 0.2
            vec[index] += sign * weight
        # bigrams add a little word-order signal
        for first, second in zip(tokens, tokens[1:]):
            digest = int(hashlib.md5(f"{first}_{second}".encode("utf-8")).hexdigest(), 16)
            idx = digest % self.dimensions
            sign = 1.0 if (digest >> 20) % 2 == 0 else -1.0
            vec[idx] += sign * 0.35
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def scheme_document(scheme) -> str:
    parts = []
    for field in DOC_BUILDER_FIELDS:
        value = getattr(scheme, field, None)
        if value:
            parts.append(str(value))
    if scheme.tags:
        parts.append(" ".join(scheme.tags))
    if scheme.required_documents:
        parts.append(" ".join(d.name for d in scheme.required_documents))
    return " \n ".join(parts)


class SchemeRetriever:
    def __init__(self) -> None:
        self.embedder = HashingEmbedder()
        self._signature = None
        self._session = None
        self._entries: list[dict] = []

    def _current_signature(self):
        from app.models import GovernmentScheme

        count = GovernmentScheme.query.count()
        latest = (
            GovernmentScheme.query.with_entities(
                GovernmentScheme.updated_at
            ).order_by(GovernmentScheme.updated_at.desc()).first()
        )
        return count, (latest[0].isoformat() if latest and latest[0] else "")

    def refresh(self, force: bool = False) -> None:
        from app.extensions import db
        from app.models import GovernmentScheme

        # Cached entries hold ORM instances.  A new request gets a fresh
        # SQLAlchemy session, which would leave those instances detached, so the
        # cache is tied to the session object that built it.
        session = db.session()
        signature = self._current_signature()
        if not force and signature == self._signature and session is self._session:
            return
        schemes = (
            GovernmentScheme.query.filter_by(status="active")
            .order_by(GovernmentScheme.name)
            .all()
        )
        entries = []
        for scheme in schemes:
            document = scheme_document(scheme)
            entries.append(
                {
                    "scheme": scheme,
                    "text": document,
                    "embedding": self.embedder.embed(document),
                    "tokens": set(tokenize(document, expand=False)),
                }
            )
        self._entries = entries
        self._signature = signature
        self._session = session

    def invalidate(self) -> None:
        self._signature = None

    @property
    def size(self) -> int:
        self.refresh()
        return len(self._entries)

    def search(self, query: str, limit: int = 8, filters: dict | None = None) -> list[dict]:
        self.refresh()
        filters = filters or {}
        state = (filters.get("state") or "").strip().lower()
        level = (filters.get("level") or "").strip().lower()
        category = (filters.get("category") or "").strip().lower()

        candidates = self._entries
        if state:
            candidates = [
                e for e in candidates
                if (e["scheme"].level == "central")
                or (e["scheme"].state or "").lower() == state
            ]
        if level:
            candidates = [e for e in candidates if e["scheme"].level == level]
        if category:
            candidates = [e for e in candidates if e["scheme"].category == category]

        query = (query or "").strip()
        if not query:
            ordered = sorted(
                (e["scheme"] for e in candidates),
                key=lambda s: (bool(s.is_verified), s.view_count or 0, s.name.lower()),
                reverse=True,
            )
            return [{"scheme": s, "score": 0.0, "matched_terms": []} for s in ordered[:limit]]

        q_vec = self.embedder.embed(query)
        q_tokens = set(tokenize(query, expand=False))
        results = []
        for entry in candidates:
            sim = cosine(q_vec, entry["embedding"])
            overlap = q_tokens & entry["tokens"]
            keyword_score = len(overlap) / (len(q_tokens) or 1)
            score = 0.72 * max(sim, 0) + 0.28 * keyword_score
            if entry["scheme"].is_verified:
                score += 0.02
            if score > 0.01:
                results.append(
                    {
                        "scheme": entry["scheme"],
                        "score": round(min(score, 1.0), 4),
                        "matched_terms": sorted(overlap)[:6],
                    }
                )
        results.sort(key=lambda r: r["score"], reverse=True)
        return results[:limit]

    def for_profile(self, context: dict, limit: int = 8) -> list[dict]:
        """Build a natural-language query from structured profile fields."""
        parts = []
        if context.get("occupation"):
            parts.append(str(context["occupation"]).replace("_", " "))
        if context.get("is_student"):
            parts.append("student education scholarship")
        if context.get("gender") == "female":
            parts.append("women girl")
        if context.get("category") and context["category"] != "general":
            parts.append(f"{context['category']} category")
        if context.get("state"):
            parts.append(str(context["state"]))
        if context.get("area_type") == "rural":
            parts.append("rural village")
        if context.get("is_bpl") or context.get("ration_card_type") in {"aay", "phh"}:
            parts.append("below poverty line food security")
        if context.get("is_street_vendor"):
            parts.append("street vendor")
        if context.get("is_artisan"):
            parts.append("artisan craftsman")
        if context.get("has_business"):
            parts.append("business enterprise loan")
        if context.get("disability_percent"):
            parts.append("disability support")
        if context.get("annual_income") is not None:
            try:
                income = int(context["annual_income"])
                if income <= 250000:
                    parts.append("low income family")
            except (TypeError, ValueError):
                pass
        query = " ".join(parts) or "government welfare schemes"
        filters = {"state": context.get("state") or ""}
        return self.search(query, limit=limit, filters=filters)


def get_retriever() -> SchemeRetriever:
    retriever = current_app.extensions.get("scheme_retriever")
    if retriever is None:
        retriever = SchemeRetriever()
        current_app.extensions["scheme_retriever"] = retriever
    return retriever


def invalidate_retriever() -> None:
    retriever = current_app.extensions.get("scheme_retriever")
    if retriever:
        retriever.invalidate()
