import asyncio

import httpx
import pytest
from app.search import DESCRIPTIONS, base, bm25, rank
from test_catalog import DISHES, client, load  # noqa: F401
from twiggy_common.config import Settings

retrieval = load("retrieval", "evaluations/retrieval.py")


def test_every_dish_has_a_description_and_labels_are_real():
    assert {base(d["name"]) for d in DISHES} == set(DESCRIPTIONS)
    assert all(set(v) <= set(DESCRIPTIONS) for v in retrieval.QUERIES.values())


def test_keyword_quality_floor():
    (_, recall, ndcg), used = asyncio.run(retrieval.evaluate(None, Settings(_env_file=None)))
    assert used == 0 and recall > 0.3 and ndcg > 0.3
    assert max(bm25("seafood"), key=bm25("seafood").get) in {"Fish Fry", "Crab Masala",
                                                           "Prawn Curry"}


class Vectors:
    search_vectors = property(lambda self: self)

    def find(self, _):
        return self

    async def to_list(self):
        return [{"name": "Rasmalai", "vector": [1.0, 0.0]},
                {"name": "Fish Fry", "vector": [0.0, 1.0]}]


@pytest.mark.parametrize("status,semantic", [(200, True), (500, False)])
def test_embeddings_are_used_and_failures_degrade(status, semantic):
    reply = {"data": [{"embedding": [1.0, 0.1]}]}
    transport = httpx.MockTransport(lambda _: httpx.Response(status, json=reply))
    s = Settings(_env_file=None, openai_api_key="k", embedding_model=f"m{status}")
    scores, used = asyncio.run(rank(Vectors(), s, "zzz sweet", None, transport))
    assert used is semantic and scores["Rasmalai"] > 0


def test_ranking_cannot_break_hard_filters(client):  # noqa: F811
    params = {"city": "Delhi", "query": "butter chicken", "diet": "veg",
              "exclude_allergens": ["peanut"], "limit": 50}
    items = client.get("/api/v1/dishes", params=params).json()["items"]
    assert items and all(d["veg_type"] == "veg" and "peanut" not in d["allergens"] for d in items)
    assert [d["relevance"] for d in items] == sorted((d["relevance"] for d in items), reverse=True)


def test_similar_and_milder(client):  # noqa: F811
    params = {"city": "Delhi", "similar_to": "butter chicken", "milder": True, "limit": 50}
    items = client.get("/api/v1/dishes", params=params).json()["items"]
    anchor = [d["spice_level"] for d in DISHES if base(d["name"]) == "Butter Chicken"]
    assert items and all(base(d["name"]) != "Butter Chicken" for d in items)
    assert all(d["spice_level"] < max(anchor) for d in items)
