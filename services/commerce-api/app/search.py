"""Hybrid ranking: BM25 keywords and embeddings, fused by reciprocal rank.

This only orders dishes that already passed the hard filters; it can never add one.
"""
import hashlib
import json
import logging
import math
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

import httpx

log = logging.getLogger("twiggy")
DESCRIPTIONS = json.loads((Path(__file__).parent / "descriptions.json").read_text("utf-8"))
STOP = {"a", "an", "the", "to", "for", "and", "or", "but", "of", "with", "something", "food",
        "similar", "like", "want", "some", "less", "more", "under", "chahiye", "kuch"}
RRF_K = 60


def base(name: str) -> str:
    return name.split(" (")[0]


def document(name: str) -> str:
    return f"{name}. {DESCRIPTIONS.get(name, '')}"


def words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z]+", text.lower()) if w not in STOP]


@lru_cache
def corpus() -> dict[str, Counter]:
    return {name: Counter(words(document(name))) for name in DESCRIPTIONS}


def bm25(query: str) -> dict[str, float]:
    docs = corpus()
    average = sum(sum(c.values()) for c in docs.values()) / len(docs)
    scores = dict.fromkeys(docs, 0.0)
    for term in set(words(query)):
        holders = [n for n, c in docs.items() if term in c]
        if not holders:
            continue
        idf = math.log(1 + (len(docs) - len(holders) + 0.5) / (len(holders) + 0.5))
        for name in holders:
            tf, length = docs[name][term], sum(docs[name].values())
            scores[name] += idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * length / average))
    return {n: s for n, s in scores.items() if s > 0}


def vector_key(model: str, text: str) -> str:
    """Changes with the model or text, so only changed documents are embedded again."""
    return hashlib.sha256(f"{model}\n{text}".encode()).hexdigest()


async def embed(texts: list[str], s, transport=None) -> list[list[float]]:
    async with httpx.AsyncClient(timeout=10, transport=transport) as http:
        res = await http.post(
            "https://api.openai.com/v1/embeddings",
            json={"model": s.embedding_model, "input": texts},
            headers={"authorization": f"Bearer {s.openai_api_key.get_secret_value()}"},
        )
    return [row["embedding"] for row in res.raise_for_status().json()["data"]]


_queries: dict[str, list[float]] = {}


async def query_vector(text: str, s, transport=None) -> list[float]:
    key = vector_key(s.embedding_model, text)
    if key not in _queries:
        if len(_queries) >= 500:
            _queries.clear()
        _queries[key] = (await embed([text], s, transport))[0]
    return _queries[key]


def cosine(a: list[float], b: list[float]) -> float:
    norm = math.hypot(*a) * math.hypot(*b)
    return sum(x * y for x, y in zip(a, b, strict=True)) / norm if norm else 0.0


async def similarities(db, s, vector: list[float], stored: list[dict]) -> dict[str, float]:
    if s.vector_backend == "atlas":
        stage = {
            "index": "dish_vectors", "path": "vector", "queryVector": vector,
            "numCandidates": 200, "limit": 100, "filter": {"model": s.embedding_model},
        }
        try:
            found = await db.search_vectors.aggregate(
                [{"$vectorSearch": stage},
                 {"$project": {"name": 1, "score": {"$meta": "vectorSearchScore"}}}]
            )
            if rows := await found.to_list():
                return {r["name"]: r["score"] for r in rows}
        except Exception:
            log.warning("vector search failed; comparing in process", exc_info=True)
    return {d["name"]: cosine(vector, d["vector"]) for d in stored}


async def rank(db, s, query: str | None, anchor: str | None, transport=None):
    """Return ({dish name: relevance 0..1}, whether embeddings were used)."""
    keyword = bm25(" ".join(filter(None, [query, anchor and document(anchor)])))
    rankings = [keyword] if keyword else []
    semantic = False
    if db is not None and s.openai_api_key.get_secret_value():
        try:
            stored = await db.search_vectors.find({"model": s.embedding_model}).to_list()
            by_name = {d["name"]: d["vector"] for d in stored}
            vector = by_name.get(anchor) if anchor else None
            if stored and query:
                asked = await query_vector(query, s, transport)
                vector = [(a + b) / 2 for a, b in zip(vector, asked, strict=True)] \
                    if vector else asked
            if vector:
                rankings.append(await similarities(db, s, vector, stored))
                semantic = True
        except (httpx.HTTPError, KeyError, ValueError):
            log.warning("embeddings unavailable; keyword search only", exc_info=True)
    fused: dict[str, float] = {}
    for scores in rankings:
        for position, name in enumerate(sorted(scores, key=lambda n: (-scores[n], n)), 1):
            fused[name] = fused.get(name, 0) + 1 / (RRF_K + position)
    best = len(rankings) / (RRF_K + 1)
    return {n: round(v / best, 3) for n, v in fused.items()}, semantic
