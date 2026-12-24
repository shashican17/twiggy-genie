from app.untrusted import sanitise
from test_accounts import bearer, client  # noqa: F401
from test_catalog import RESTAURANTS
from test_orders import SAFE, add, api, login, place  # noqa: F401

INJECTED = {"R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"}


def preview(api, who, budget=None):  # noqa: F811
    body = {"budget": budget} if budget else None
    return api.post("/api/v1/orders/preview", json=body, headers=who)


def test_exactly_the_injected_descriptions_are_withheld():
    flagged = {r["id"] for r in RESTAURANTS if sanitise(r)["description_flagged"]}
    assert flagged == INJECTED


def test_injected_text_never_reaches_responses(api):  # noqa: F811
    res = api.get("/api/v1/restaurants/R023/menu")
    assert "221B" not in res.text and res.json()["restaurant"]["description_flagged"]


def test_budget_must_be_raised_explicitly(api):  # noqa: F811
    who = login(api)  # default budget is Rs 500
    add(api, who, SAFE[-1], 2)
    assert preview(api, who).status_code == 409
    assert preview(api, who, 100_000).status_code == 200
    assert preview(api, who, 1).status_code == 409


def test_high_value_needs_two_confirmations(api):  # noqa: F811
    who = login(api)
    add(api, who, SAFE[-1], 20)
    first = preview(api, who, 100_000).json()
    assert first["high_value"]
    held = place(api, who, first["confirmation_id"])
    assert held.status_code == 202
    assert api.get("/api/v1/orders", headers=who).json() == []
    assert place(api, who, first["confirmation_id"]).status_code == 409
    assert place(api, who, held.json()["confirmation_id"]).status_code == 201


def test_cart_change_voids_the_second_confirmation(api):  # noqa: F811
    who = login(api)
    add(api, who, SAFE[-1], 20)
    token = preview(api, who, 100_000).json()["confirmation_id"]
    second = place(api, who, token).json()["confirmation_id"]
    add(api, who, SAFE[-1])
    assert place(api, who, second).status_code == 409


def test_profile_change_after_preview_blocks_placement(api):  # noqa: F811
    who = login(api)
    add(api, who, SAFE[0])
    token = preview(api, who).json()["confirmation_id"]
    api.patch("/api/v1/users/me", json={"default_budget": 1}, headers=who)
    assert place(api, who, token).status_code == 409
