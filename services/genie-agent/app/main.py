from contextlib import asynccontextmanager

from pymongo import AsyncMongoClient
from twiggy_common.app import create_app
from twiggy_common.config import get_settings
from twiggy_genie.api import router


@asynccontextmanager
async def lifespan(app):
    s = get_settings()
    client = AsyncMongoClient(s.mongodb_uri, serverSelectionTimeoutMS=2000)
    app.state.db = client[s.mongodb_database]
    try:
        yield
    finally:
        await client.close()


async def ping() -> None:
    await app.state.db.command("ping")


app = create_app("genie-agent", ready=ping, lifespan=lifespan)
app.include_router(router)
