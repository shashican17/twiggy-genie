import pytest
from test_accounts import client  # noqa: F401
from test_orders import DISHES, OPEN, api, login  # noqa: F401
from twiggy_genie.restrictions import stated_allergens


@pytest.mark.parametrize(
    "text,expected",
    [
        ("peanuts bilkul nahi", {"peanut"}),
        ("mujhe doodh se allergy hai", {"dairy"}),
        ("bina anda wala", {"egg"}),
        ("no nuts please", {"peanut", "tree_nut"}),
        ("I am allergic to soy", {"soy"}),
        ("gluten-free jain food", {"gluten"}),
        ("peanut chikki do", set()),
        ("kuch spicy chahiye", set()),
    ],
)
def test_allergies_stated_in_chat(text, expected):
    assert stated_allergens(text) == expected


def test_cart_refuses_an_allergen_excluded_for_the_request(api):  # noqa: F811
    dish = next(
        d for d in DISHES
        if d["restaurant_id"] in OPEN and d["veg_type"] == "veg" and d["allergens"] == ["dairy"]
    )
    body = {"dish_id": dish["id"], "exclude_allergens": ["dairy"]}
    res = api.post("/api/v1/carts/items", json=body, headers=login(api))
    assert res.status_code == 409
