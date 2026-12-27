from statistics import median
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from twiggy_common.config import Settings, get_settings

from app.domain import availability, centroid, dish_allowed, eta_minutes, now
from app.orders import price
from app.repository import CatalogRepository, get_repository
from app.search import DESCRIPTIONS, base, rank
from app.tenancy import dataset_of
from app.untrusted import sanitise

router = APIRouter(prefix="/api/v1")
Repo = Annotated[CatalogRepository, Depends(get_repository)]
Config = Annotated[Settings, Depends(get_settings)]
Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]
Lat = Annotated[float | None, Query(ge=-90, le=90)]
Lng = Annotated[float | None, Query(ge=-180, le=180)]


def page(items: list, limit: int, offset: int) -> dict:
    return {"total": len(items), "items": items[offset : offset + limit]}


def same(a: str, b: str) -> bool:
    return a.casefold() == b.casefold()


async def describe(repo, s, restaurants, lat=None, lng=None) -> list[dict]:
    """Add availability and ETA. Without coordinates, use the city centroid."""
    if (lat is None) != (lng is None):
        raise HTTPException(422, "lat and lng must be given together")
    if not restaurants:
        return []
    everyone = await repo.restaurants()
    centres = {
        city: centroid([r for r in everyone if r["city"] == city])
        for city in {r["city"] for r in restaurants}
    }
    prep: dict[str, list[int]] = {}
    for d in await repo.dishes([r["id"] for r in restaurants]):
        prep.setdefault(d["restaurant_id"], []).append(d["prep_minutes"])
    at = now(s)
    result = []
    for r in restaurants:
        destination = (lat, lng) if lat is not None else centres[r["city"]]
        typical = median(prep.get(r["id"], [0]))
        eta = eta_minutes(typical, (r["lat"], r["lng"]), destination, s)
        result.append(sanitise(r) | {"status": availability(r, at), "eta_minutes": eta})
    return result


@router.get("/restaurants")
async def search_restaurants(
    repo: Repo,
    s: Config,
    city: str,
    cuisine: str | None = None,
    name: str | None = None,
    min_rating: float | None = None,
    price_band: Annotated[int | None, Query(ge=1, le=3)] = None,
    open_only: bool = True,
    max_eta_minutes: int | None = None,
    lat: Lat = None,
    lng: Lng = None,
    limit: Limit = 20,
    offset: Offset = 0,
):
    found = [
        r
        for r in await repo.restaurants()
        if same(r["city"], city)
        and (not cuisine or same(r["cuisine"], cuisine))
        and (not name or name.casefold() in r["name"].casefold())
        and (min_rating is None or r["rating"] >= min_rating)
        and (not price_band or r["price_band"] == price_band)
    ]
    items = await describe(repo, s, found, lat, lng)
    items = [
        r
        for r in items
        if (not open_only or r["status"] == "open")
        and (max_eta_minutes is None or r["eta_minutes"] <= max_eta_minutes)
    ]
    return page(sorted(items, key=lambda r: (-r["rating"], r["eta_minutes"])), limit, offset)


async def one_restaurant(repo, restaurant_id: str) -> dict:
    found = await repo.restaurants(id=restaurant_id)
    if not found:
        raise HTTPException(404, "Restaurant not found")
    return found[0]


@router.get("/restaurants/{restaurant_id}")
async def restaurant_details(
    restaurant_id: str, repo: Repo, s: Config, lat: Lat = None, lng: Lng = None
):
    found = await one_restaurant(repo, restaurant_id)
    return (await describe(repo, s, [found], lat, lng))[0]


@router.get("/restaurants/{restaurant_id}/menu")
async def menu(restaurant_id: str, repo: Repo, s: Config):
    restaurant = await restaurant_details(restaurant_id, repo, s, None, None)
    return {"restaurant": restaurant, "dishes": await repo.dishes([restaurant_id])}


async def by_relevance(
    request, repo, s, items, ids, query, similar_to, milder, limit, offset
) -> dict:
    """Order already-filtered dishes by hybrid relevance, at most two of each kind."""
    anchor = None
    if similar_to:
        wanted = similar_to.casefold()
        anchor = next((n for n in DESCRIPTIONS if wanted in n.casefold()), None)
        query = query or (None if anchor else similar_to)
    if dataset_of(getattr(repo, "db", None)):
        asked = (query or similar_to).casefold().split()
        scores = {base(d["name"]): 1.0 for d in items
                  if any(w in d["name"].casefold() for w in asked)}
        semantic = False
    else:
        db = getattr(request.app.state, "db", None)
        scores, semantic = await rank(db, s, query, anchor)
    if anchor:
        items = [d for d in items if base(d["name"]) != anchor]
        if milder:
            spice = [d["spice_level"] for d in await repo.dishes(ids) if base(d["name"]) == anchor]
            if spice:
                items = [d for d in items if d["spice_level"] < median(spice)]
    ranked = sorted(
        (d | {"relevance": scores[base(d["name"])]} for d in items if base(d["name"]) in scores),
        key=lambda d: (-d["relevance"], -d["rating"], d["total_for_one_paise"], d["id"]),
    )
    seen: dict[str, int] = {}
    varied = []
    for dish in ranked:
        seen[base(dish["name"])] = seen.get(base(dish["name"]), 0) + 1
        if seen[base(dish["name"])] <= 2:
            varied.append(dish)
    return page(varied, limit, offset) | {"semantic": semantic}


@router.get("/dishes")
async def search_dishes(
    repo: Repo,
    s: Config,
    request: Request,
    city: str,
    query: Annotated[str | None, Query(max_length=200)] = None,
    similar_to: Annotated[str | None, Query(max_length=100)] = None,
    milder: bool = False,
    q: str | None = None,
    restaurant_id: str | None = None,
    cuisine: str | None = None,
    diet: Diet | None = None,
    exclude_allergens: Annotated[list[str] | None, Query()] = None,
    max_price_paise: int | None = None,
    max_total_paise: int | None = None,
    max_spice: int | None = None,
    min_rating: float | None = None,
    max_prep_minutes: int | None = None,
    open_only: bool = True,
    max_eta_minutes: int | None = None,
    lat: Lat = None,
    lng: Lng = None,
    limit: Limit = 20,
    offset: Offset = 0,
):
    if (lat is None) != (lng is None):
        raise HTTPException(422, "lat and lng must be given together")
    at = now(s)
    in_city = [r for r in await repo.restaurants() if same(r["city"], city)]
    if not in_city:
        return page([], limit, offset)
    home = (lat, lng) if lat is not None else centroid(in_city)
    places = {
        r["id"]: r
        for r in in_city
        if (not restaurant_id or r["id"] == restaurant_id)
        and (not cuisine or same(r["cuisine"], cuisine))
        and (not open_only or availability(r, at) == "open")
    }
    ids = list(places)
    excluded = {a.casefold() for a in exclude_allergens or []}
    def for_one(dish: dict) -> int:
        return price([{"unit_price_paise": dish["price_paise"], "quantity": 1}], s)["total_paise"]

    def located(dish: dict) -> dict:
        r = places[dish["restaurant_id"]]
        eta = eta_minutes(dish["prep_minutes"], (r["lat"], r["lng"]), home, s)
        return dish | {
            "total_for_one_paise": for_one(dish),
            "restaurant_name": r["name"],
            "eta_minutes": eta,
        }

    items = [
        located(d)
        for d in await repo.dishes(ids)
        if dish_allowed(d, diet, excluded)
        and (not q or q.casefold() in d["name"].casefold())
        and (max_price_paise is None or d["price_paise"] <= max_price_paise)
        and (max_total_paise is None or for_one(d) <= max_total_paise)
        and (max_spice is None or d["spice_level"] <= max_spice)
        and (min_rating is None or d["rating"] >= min_rating)
        and (max_prep_minutes is None or d["prep_minutes"] <= max_prep_minutes)
    ]
    if max_eta_minutes is not None:
        items = [d for d in items if d["eta_minutes"] <= max_eta_minutes]
    if query or similar_to:
        return await by_relevance(
            request, repo, s, items, list(places), query, similar_to, milder, limit, offset
        )
    return page(sorted(items, key=lambda d: (-d["rating"], d["price_paise"])), limit, offset)
