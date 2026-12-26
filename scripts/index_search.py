"""Embed dish descriptions into MongoDB. Re-running only embeds what changed."""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "services" / "commerce-api"))
from app.search import DESCRIPTIONS, document, embed, vector_key
from pymongo import MongoClient
from pymongo.operations import SearchIndexModel
from twiggy_common.config import get_settings


def main() -> None:
    s = get_settings()
    if not s.openai_api_key.get_secret_value():
        raise SystemExit("Set OPENAI_API_KEY in .env")
    with MongoClient(s.mongodb_uri, serverSelectionTimeoutMS=5000) as client:
        vectors = client[s.mongodb_database].search_vectors
        wanted = {vector_key(s.embedding_model, document(n)): n for n in DESCRIPTIONS}
        have = {d["_id"] for d in vectors.find({}, {"_id": 1})}
        new = [(k, n) for k, n in wanted.items() if k not in have]
        if new:
            made = asyncio.run(embed([document(n) for _, n in new], s))
            vectors.insert_many(
                [{"_id": k, "name": n, "model": s.embedding_model, "vector": v}
                 for (k, n), v in zip(new, made, strict=True)]
            )
        stale = vectors.delete_many({"_id": {"$nin": list(wanted)}}).deleted_count
        print(f"embedded {len(new)}, unchanged {len(wanted) - len(new)}, removed {stale}")
        if s.vector_backend == "atlas" and not list(vectors.list_search_indexes("dish_vectors")):
            size = len(vectors.find_one()["vector"])
            fields = [
                {"type": "vector", "path": "vector", "numDimensions": size,
                 "similarity": "cosine"},
                {"type": "filter", "path": "model"},
            ]
            vectors.create_search_index(SearchIndexModel(
                definition={"fields": fields}, name="dish_vectors", type="vectorSearch"
            ))
            print("Atlas index requested; it takes a few minutes to build")


if __name__ == "__main__":
    main()
