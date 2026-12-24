"""Load data/seed into MongoDB. Safe to run repeatedly; source files are only read."""
import json
from pathlib import Path

from pymongo import MongoClient, ReplaceOne
from twiggy_common.config import get_settings

SEED = Path(__file__).parents[1] / "data" / "seed"


def load() -> tuple[list[dict], list[dict]]:
    restaurants, dishes = (
        json.loads((SEED / f"{n}.json").read_text(encoding="utf-8"))
        for n in ("restaurants", "dishes")
    )
    ids = {r["id"] for r in restaurants}
    if orphans := [d["id"] for d in dishes if d["restaurant_id"] not in ids]:
        raise ValueError(f"Dishes without a restaurant: {orphans[:5]}")
    for d in dishes:
        d["price_paise"] = round(d.pop("price") * 100)
    return restaurants, dishes


def seed(db) -> dict[str, int]:
    restaurants, dishes = load()
    for name, rows in (("restaurants", restaurants), ("dishes", dishes)):
        ops = [ReplaceOne({"_id": r["id"]}, {"_id": r["id"], **r}, upsert=True) for r in rows]
        db[name].bulk_write(ops, ordered=False)
        db[name].create_index("id", unique=True)
    db.dishes.create_index("restaurant_id")
    return {n: db[n].count_documents({}) for n in ("restaurants", "dishes")}


if __name__ == "__main__":
    s = get_settings()
    with MongoClient(s.mongodb_uri, serverSelectionTimeoutMS=5000) as client:
        print(seed(client[s.mongodb_database]))
