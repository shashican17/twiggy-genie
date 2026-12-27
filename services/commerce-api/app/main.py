import asyncio
from contextlib import asynccontextmanager

from pymongo import AsyncMongoClient
from twiggy_common.app import create_app
from twiggy_common.config import get_settings

from app.account_routes import router as accounts
from app.accounts import ensure_indexes
from app.dataset_routes import router as datasets
from app.google import router as google
from app.meals import router as meals
from app.order_routes import router as orders
from app.orders import run_simulator
from app.preferences import router as preferences
from app.recommend import router as recommend
from app.routes import router
from app.weather import router as weather


@asynccontextmanager
async def lifespan(app):
    s = get_settings()
    client = AsyncMongoClient(s.mongodb_uri, serverSelectionTimeoutMS=2000, tz_aware=True)
    app.state.db = client[s.mongodb_database]
    worker = asyncio.create_task(run_simulator(app.state.db, s))
    try:
        yield
    finally:
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)
        await client.close()


async def ping() -> None:
    await app.state.db.command("ping")
    if len(get_settings().jwt_secret.get_secret_value()) < 32:
        raise RuntimeError("JWT_SECRET must be at least 32 characters")
    await ensure_indexes(app.state.db)


app = create_app("commerce-api", ready=ping, lifespan=lifespan)
app.include_router(router)
app.include_router(router)
app.include_router(accounts)
app.include_router(orders)
app.include_router(preferences)
app.include_router(weather)
app.include_router(meals)
app.include_router(recommend)
app.include_router(google)
app.include_router(datasets)
