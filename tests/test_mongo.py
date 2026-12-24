"""Real-database check of seeding and the repository. Skipped when MongoDB is not running."""
import asyncio
import os

import pytest
from app.repository import CatalogRepository
from pymongo import AsyncMongoClient, MongoClient
from pymongo.errors import ServerSelectionTimeoutError
from test_catalog import load
from twiggy_common.config import Settings

DB = "twiggy_test"


def test_seed_is_repeatable_and_queryable():
    uri = Settings().mongodb_uri
    with MongoClient(uri, serverSelectionTimeoutMS=2000) as client:
        try:
            client.drop_database(DB)
        except ServerSelectionTimeoutError:
            if os.getenv("REQUIRE_MONGO"):
                raise
            pytest.skip("MongoDB is not running")
        seed = load("seed_db", "scripts/seed.py").seed
        expected = {"restaurants": 120, "dishes": 3000}
        assert seed(client[DB]) == expected
        assert seed(client[DB]) == expected

        async def query():
            async with AsyncMongoClient(uri) as mongo:
                repo = CatalogRepository(mongo[DB])
                return await repo.restaurants(id="R001"), await repo.dishes(["R001"])

        restaurants, dishes = asyncio.run(query())
        assert restaurants[0]["id"] == "R001" and len(dishes) == 25
        client.drop_database(DB)
