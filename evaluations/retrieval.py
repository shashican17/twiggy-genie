"""Precision, recall and NDCG at 5 for keyword and hybrid ranking, on labelled queries."""
import asyncio
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "services" / "commerce-api"))
from app.search import rank
from pymongo import AsyncMongoClient
from twiggy_common.config import get_settings

QUERIES = json.loads((Path(__file__).parent / "retrieval.json").read_text("utf-8"))


def metrics(ranked: list[str], relevant: list[str], k: int = 5) -> tuple[float, float, float]:
    hits = [name in relevant for name in ranked[:k]]
    gain = sum(1 / math.log2(i + 2) for i, hit in enumerate(hits) if hit)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(k, len(relevant))))
    return sum(hits) / k, sum(hits) / len(relevant), gain / ideal


async def evaluate(db, s) -> tuple[list[float], int]:
    totals, used = [0.0, 0.0, 0.0], 0
    for query, relevant in QUERIES.items():
        scores, semantic = await rank(db, s, query, None)
        used += semantic
        ranked = sorted(scores, key=lambda n: (-scores[n], n))
        totals = [t + m for t, m in zip(totals, metrics(ranked, relevant), strict=True)]
    return [round(t / len(QUERIES), 3) for t in totals], used


async def main() -> None:
    s = get_settings()
    async with AsyncMongoClient(s.mongodb_uri) as client:
        for label, db in (("keyword", None), ("hybrid", client[s.mongodb_database])):
            (p, r, n), used = await evaluate(db, s)
            print(f"{label:8} P@5={p}  R@5={r}  NDCG@5={n}  embeddings used: {used}/{len(QUERIES)}")


if __name__ == "__main__":
    asyncio.run(main())
