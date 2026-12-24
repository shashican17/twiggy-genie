from fastapi import Request


class CatalogRepository:
    def __init__(self, db):
        self.db = db

    async def restaurants(self, **query) -> list[dict]:
        return await self.db.restaurants.find(query, {"_id": 0}).sort("id").to_list()

    async def dishes(self, restaurant_ids: list[str]) -> list[dict]:
        query = {"restaurant_id": {"$in": restaurant_ids}}
        return await self.db.dishes.find(query, {"_id": 0}).sort("id").to_list()


def get_repository(request: Request) -> CatalogRepository:
    return CatalogRepository(request.app.state.db)
