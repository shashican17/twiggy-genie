from app.recommend import score
from pymongo import MongoClient
from test_accounts import client  # noqa: F401
from test_orders import SAFE, add, api, confirm, login, place  # noqa: F401
from twiggy_common.config import get_settings

NONE = {"times": {}, "stars": {}, "this_period": set(), "restaurants": set(),
        "cuisine": None, "average_total": None}
DISH = {"id": "D1", "restaurant_id": "R1", "cuisine": "X", "rating": 4.0, "total_paise": 100}


def test_score_explains_itself():
    assert score(DISH, NONE) == (2.0, ["Rated 4.0 by diners"])
    liked = NONE | {"times": {"D1": 2}, "stars": {"D1": [5]}}
    points, reasons = score(DISH, liked)
    assert points == 16 and reasons == ["You've ordered it 2 time(s)", "You rated it 5/5"]
    assert score(DISH, NONE | {"stars": {"D1": [1]}})[0] < 0


def test_rating_and_recommendations(api):  # noqa: F811
    who, stranger = login(api), login(api)
    add(api, who, SAFE[0])
    order_id = place(api, who, confirm(api, who)).json()["order_id"]
    url = f"/api/v1/orders/{order_id}/rating"
    assert api.post(url, json={"stars": 5}, headers=who).status_code == 409
    assert api.post(url, json={"stars": 5}, headers=stranger).status_code == 404
    s = get_settings()
    with MongoClient(s.mongodb_uri) as mongo:
        mongo[s.mongodb_database].orders.update_one(
            {"_id": order_id}, {"$set": {"status": "DELIVERED"}}
        )
    assert api.post(url, json={"stars": 5}, headers=who).status_code == 200
    top = api.get("/api/v1/recommendations", headers=who).json()["items"][0]
    assert top["dish_id"] == SAFE[0]["id"] and "You rated it 5/5" in top["reasons"]
    other = api.get("/api/v1/recommendations", headers=stranger).json()
    assert other["based_on_orders"] == 0
    if SAFE[0]["allergens"]:
        change = {"allergens": SAFE[0]["allergens"]}
        api.patch("/api/v1/users/me", json=change, headers=who)
        items = api.get("/api/v1/recommendations", headers=who).json()["items"]
        assert SAFE[0]["id"] not in [i["dish_id"] for i in items]
