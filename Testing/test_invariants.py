"""
Unit tests for Twiggy Genie core business logic invariants (I1-I6)
and Phase 1 filters (search, menu, ETA, cart, order lifecycle).
"""
from datetime import datetime, timedelta
import pytest

from core import commerce
from core.errors import (
    AllergenBlockedError,
    CancelNotAllowedError,
    CartEmptyError,
    ConfirmationExpiredError,
    ConfirmationMismatchError,
    DietBlockedError,
    HighValueConfirmationRequiredError,
    InvalidQuantityError,
    MissingAllergenDataError,
    RestaurantClosedError,
    RestaurantMismatchError,
)


def make_restaurant(
    rid="R001",
    name="Spice Garden",
    city="Bengaluru",
    cuisine="North Indian",
    is_open=True,
    rating=4.5,
    lat=12.9716,
    lng=77.5946,
):
    return {
        "id": rid,
        "name": name,
        "city": city,
        "cuisine": cuisine,
        "is_open": is_open,
        "rating": rating,
        "lat": lat,
        "lng": lng,
    }


def make_dish(
    did="D0001",
    rid="R001",
    name="Paneer Tikka",
    veg_type="veg",
    jain_friendly=True,
    spice_level=3,
    allergens=None,
    price=250,
    prep_minutes=15,
    rating=4.4,
):
    dish = {
        "id": did,
        "restaurant_id": rid,
        "name": name,
        "veg_type": veg_type,
        "jain_friendly": jain_friendly,
        "spice_level": spice_level,
        "price": price,
        "prep_minutes": prep_minutes,
        "rating": rating,
    }
    if allergens is not None:
        dish["allergens"] = allergens
    else:
        dish["allergens"] = []
    return dish


def make_profile(
    diet="veg",
    city="Bengaluru",
    allergens=None,
    budget=500,
    address="123 MG Road, Bengaluru",
    lat=12.9716,
    lng=77.5946,
):
    return {
        "diet": diet,
        "city": city,
        "allergens": allergens or [],
        "budget": budget,
        "address": address,
        "lat": lat,
        "lng": lng,
    }


def empty_cart(user_id="user-1"):
    return {"user_id": user_id, "items": [], "restaurant_id": None, "total": 0}


# ============= I1: Allergen safety =============

def test_i1_blocks_dish_with_user_allergen():
    rest = make_restaurant()
    dish = make_dish(name="Peanut Masala", allergens=["peanut"])
    profile = make_profile(allergens=["peanut"])

    with pytest.raises(AllergenBlockedError):
        commerce.add_to_cart(empty_cart(), dish, 1, "add", profile, rest)


def test_i1_blocks_dish_with_missing_allergen_data():
    rest = make_restaurant()
    dish = make_dish(name="Mystery Curry")
    dish["allergens"] = None
    profile = make_profile(allergens=["peanut"])

    with pytest.raises(MissingAllergenDataError):
        commerce.add_to_cart(empty_cart(), dish, 1, "add", profile, rest)


def test_i1_validate_cart_safety_blocks_allergen_on_preview_or_place():
    rest = make_restaurant()
    safe_dish = make_dish(name="Peanut Curry", allergens=["peanut"])
    cart = commerce.add_to_cart(empty_cart(), safe_dish, 1, "add", make_profile(allergens=[]), rest)

    # User updates profile to add peanut allergy after adding to cart
    allergic_profile = make_profile(allergens=["peanut"])
    with pytest.raises(AllergenBlockedError):
        commerce.validate_cart_safety(cart, allergic_profile, rest, [safe_dish])


def test_i1_search_excludes_allergen_dishes():
    rest = make_restaurant()
    d_safe = make_dish(did="D1", name="Dal Tadka", allergens=[])
    d_bad = make_dish(did="D2", name="Peanut Chaat", allergens=["peanut"])
    profile = make_profile(allergens=["peanut"])

    results = commerce.search_restaurants_by_dish([rest], [d_safe, d_bad], profile)
    dish_ids = [d["id"] for r in results for d in r["matching_dishes"]]
    assert dish_ids == ["D1"]


# ============= I2: Diet enforcement =============

def test_i2_veg_blocks_nonveg_and_egg():
    rest = make_restaurant()
    profile = make_profile(diet="veg")
    nonveg = make_dish(did="D1", name="Chicken Tikka", veg_type="nonveg", jain_friendly=False)
    egg = make_dish(did="D2", name="Egg Biryani", veg_type="egg", jain_friendly=False)

    with pytest.raises(DietBlockedError):
        commerce.add_to_cart(empty_cart(), nonveg, 1, "add", profile, rest)
    with pytest.raises(DietBlockedError):
        commerce.add_to_cart(empty_cart(), egg, 1, "add", profile, rest)


def test_i2_jain_blocks_non_jain_veg_dish():
    rest = make_restaurant()
    profile = make_profile(diet="jain")
    onion_dish = make_dish(did="D1", name="Onion Pakoda", veg_type="veg", jain_friendly=False)

    with pytest.raises(DietBlockedError):
        commerce.add_to_cart(empty_cart(), onion_dish, 1, "add", profile, rest)


def test_i2_eggetarian_allows_egg_blocks_nonveg():
    rest = make_restaurant()
    profile = make_profile(diet="eggetarian")
    egg = make_dish(did="D1", name="Egg Curry", veg_type="egg", jain_friendly=False)
    nonveg = make_dish(did="D2", name="Mutton Rogan Josh", veg_type="nonveg", jain_friendly=False)

    cart = commerce.add_to_cart(empty_cart(), egg, 1, "add", profile, rest)
    assert len(cart["items"]) == 1

    with pytest.raises(DietBlockedError):
        commerce.add_to_cart(empty_cart(), nonveg, 1, "add", profile, rest)


# ============= I3: Confirmation validation =============

def test_i3_expired_confirmation_rejected():
    rest = make_restaurant()
    dish = make_dish()
    profile = make_profile()
    cart = commerce.add_to_cart(empty_cart(), dish, 1, "add", profile, rest)
    conf, _, _ = commerce.preview_order(cart, rest, profile)
    conf["expiry"] = (datetime.utcnow() - timedelta(minutes=1)).isoformat()

    with pytest.raises(ConfirmationExpiredError):
        commerce.validate_order_before_place(conf, cart, rest, profile, False, [dish])


def test_i3_cart_mismatch_rejected():
    rest = make_restaurant()
    dish = make_dish(price=200)
    profile = make_profile()
    cart = commerce.add_to_cart(empty_cart(), dish, 1, "add", profile, rest)
    conf, _, _ = commerce.preview_order(cart, rest, profile)

    # Mutate cart after preview
    commerce.add_to_cart(cart, dish, 1, "add", profile, rest)
    with pytest.raises(ConfirmationMismatchError):
        commerce.validate_order_before_place(conf, cart, rest, profile, False, [dish])


# ============= I4: High-value confirmation (> ₹2000) =============

def test_i4_high_value_order_requires_second_confirmation():
    rest = make_restaurant()
    expensive = make_dish(price=1100)
    profile = make_profile()
    cart = commerce.add_to_cart(empty_cart(), expensive, 2, "add", profile, rest)  # 2200 + 20 = 2220

    conf, _, requires_second = commerce.preview_order(cart, rest, profile)
    assert requires_second is True

    with pytest.raises(HighValueConfirmationRequiredError):
        commerce.validate_order_before_place(conf, cart, rest, profile, False, [expensive])

    # Allowed once confirmed (also needs budget_confirmed since 2220 > default budget 500)
    commerce.validate_order_before_place(conf, cart, rest, profile, True, [expensive], budget_confirmed=True)


# ============= I5: Closed restaurant =============

def test_i5_closed_restaurant_blocks_add_and_preview():
    closed = make_restaurant(is_open=False)
    dish = make_dish()
    profile = make_profile()

    with pytest.raises(RestaurantClosedError):
        commerce.add_to_cart(empty_cart(), dish, 1, "add", profile, closed)

    open_rest = make_restaurant(is_open=True)
    cart = commerce.add_to_cart(empty_cart(), dish, 1, "add", profile, open_rest)
    with pytest.raises(RestaurantClosedError):
        commerce.preview_order(cart, closed, profile)


# ============= Cart rules & search filters =============

def test_cart_single_restaurant_and_set_mode_remove():
    r1 = make_restaurant(rid="R001")
    r2 = make_restaurant(rid="R002", name="Burger Hub")
    d1 = make_dish(did="D1", rid="R001", price=200)
    d2 = make_dish(did="D2", rid="R002", price=150)
    profile = make_profile()

    cart = commerce.add_to_cart(empty_cart(), d1, 2, "add", profile, r1)
    assert cart["subtotal"] == 400
    assert cart["total"] == 420

    with pytest.raises(RestaurantMismatchError):
        commerce.add_to_cart(cart, d2, 1, "add", profile, r2)

    # Set mode updates quantity
    cart = commerce.add_to_cart(cart, d1, 3, "set", profile, r1)
    assert cart["items"][0]["quantity"] == 3

    # Set mode 0 removes item
    cart = commerce.add_to_cart(cart, d1, 0, "set", profile, r1)
    assert cart["items"] == []
    assert cart["total"] == 0

    with pytest.raises(CartEmptyError):
        commerce.preview_order(cart, r1, profile)


def test_cart_rejects_invalid_quantities():
    rest = make_restaurant()
    dish = make_dish()
    profile = make_profile()

    with pytest.raises(InvalidQuantityError):
        commerce.add_to_cart(empty_cart(), dish, 0, "add", profile, rest)
    with pytest.raises(InvalidQuantityError):
        commerce.add_to_cart(empty_cart(), dish, 21, "add", profile, rest)


def test_search_filters_price_spice_cuisine_rating_eta():
    r_good = make_restaurant(rid="R1", cuisine="South Indian", rating=4.7, lat=12.9716, lng=77.5946)
    r_far = make_restaurant(rid="R2", cuisine="South Indian", rating=4.9, lat=13.2000, lng=77.9000)
    d_match = make_dish(did="D1", rid="R1", name="Spicy Dosa", price=180, spice_level=4, prep_minutes=10)
    d_mild = make_dish(did="D2", rid="R1", name="Plain Idli", price=100, spice_level=1, prep_minutes=10)
    d_pricey = make_dish(did="D3", rid="R1", name="Royal Dosa", price=450, spice_level=4, prep_minutes=10)
    d_far = make_dish(did="D4", rid="R2", name="Spicy Dosa", price=150, spice_level=4, prep_minutes=10)
    profile = make_profile(lat=12.9716, lng=77.5946)

    results = commerce.search_restaurants_by_dish(
        [r_good, r_far],
        [d_match, d_mild, d_pricey, d_far],
        profile,
        cuisine="South Indian",
        veg=True,
        max_dish_price=250,
        min_rating=4.5,
        max_eta=25,
        min_spice=3,
        max_spice=5,
        query="dosa",
    )
    assert [r["id"] for r in results] == ["R1"]
    assert [d["id"] for d in results[0]["matching_dishes"]] == ["D1"]


def test_cancel_order_allowed_when_placed_blocked_when_preparing():
    placed_order = {
        "status": "PLACED",
        "placed_at": datetime.utcnow().isoformat(),
    }
    cancelled = commerce.cancel_order(dict(placed_order))
    assert cancelled["status"] == "CANCELLED"

    old_order = {
        "status": "PLACED",
        "placed_at": (datetime.utcnow() - timedelta(minutes=15)).isoformat(),
    }
    with pytest.raises(CancelNotAllowedError):
        commerce.cancel_order(old_order)


# ============= Budget guardrail (profile default budget) =============

def test_budget_warning_added_when_cart_exceeds_profile_budget():
    rest = make_restaurant()
    dish = make_dish(price=400)  # 400 + 20 delivery = 420 <= 500 ok
    profile = make_profile(budget=500)

    cart = commerce.add_to_cart(empty_cart(), dish, 1, "add", profile, rest)
    assert not any(w.get("type") == "budget" for w in cart.get("warnings", []))

    # Second item pushes total over budget
    dish2 = make_dish(did="D0002", name="Extra Rice", price=200)
    cart = commerce.add_to_cart(cart, dish2, 1, "add", profile, rest)
    assert cart["total"] == 620
    budget_warnings = [w for w in cart.get("warnings", []) if w.get("type") == "budget"]
    assert len(budget_warnings) == 1
    assert "620" in budget_warnings[0]["message"]


def test_budget_warning_cleared_when_cart_back_under_budget():
    rest = make_restaurant()
    dish = make_dish(price=400)
    dish2 = make_dish(did="D0002", name="Extra Rice", price=200)
    profile = make_profile(budget=500)

    cart = commerce.add_to_cart(empty_cart(), dish, 1, "add", profile, rest)
    cart = commerce.add_to_cart(cart, dish2, 1, "add", profile, rest)
    assert any(w.get("type") == "budget" for w in cart.get("warnings", []))

    cart = commerce.add_to_cart(cart, dish2, 0, "set", profile, rest)
    assert cart["total"] == 420
    assert not any(w.get("type") == "budget" for w in cart.get("warnings", []))


def test_budget_status_flags_exceeds_profile_budget():
    rest = make_restaurant()
    dish = make_dish(price=600)  # 600 + 20 = 620 > 500
    profile = make_profile(budget=500)

    cart = commerce.add_to_cart(empty_cart(), dish, 1, "add", profile, rest)
    status = commerce.budget_status(cart, profile)
    assert status["profile_budget"] == 500
    assert status["cart_total"] == 620
    assert status["exceeds_profile_budget"] is True


def test_budget_confirmation_required_blocks_place_until_confirmed():
    from core.errors import BudgetConfirmationRequiredError

    rest = make_restaurant()
    dish = make_dish(price=600)  # 620 total > budget 500
    profile = make_profile(budget=500)
    cart = commerce.add_to_cart(empty_cart(), dish, 1, "add", profile, rest)

    assert commerce.requires_budget_confirmation(cart, profile) is True
    conf, _, _ = commerce.preview_order(cart, rest, profile)

    with pytest.raises(BudgetConfirmationRequiredError):
        commerce.validate_order_before_place(conf, cart, rest, profile, False, [dish])

    commerce.validate_order_before_place(
        conf, cart, rest, profile, False, [dish], budget_confirmed=True
    )


def test_budget_confirmation_not_required_under_budget():
    rest = make_restaurant()
    dish = make_dish(price=100)  # 120 total < 500
    profile = make_profile(budget=500)
    cart = commerce.add_to_cart(empty_cart(), dish, 1, "add", profile, rest)

    assert commerce.requires_budget_confirmation(cart, profile) is False
    conf, _, _ = commerce.preview_order(cart, rest, profile)
    commerce.validate_order_before_place(conf, cart, rest, profile, False, [dish])


# ============= I5b: open_hours evaluated in IST =============

def _ist_now_min():
    from datetime import timezone, timedelta
    ist = timezone(timedelta(hours=5, minutes=30))
    now = datetime.now(ist)
    return now.hour * 60 + now.minute


def test_open_hours_window_blocks_outside_ist_hours():
    rest = make_restaurant()
    dish = make_dish()
    profile = make_profile()
    now_min = _ist_now_min()
    # 1-minute window 2 hours ahead of now (mod-overnight safe)
    start = (now_min + 120) % 1440
    end = (now_min + 121) % 1440
    rest["open_hours"] = f"{start // 60:02d}:{start % 60:02d}-{end // 60:02d}:{end % 60:02d}"

    assert commerce.restaurant_is_open_now(rest) is False
    with pytest.raises(RestaurantClosedError):
        commerce.add_to_cart(empty_cart(), dish, 1, "add", profile, rest)


def test_open_hours_window_allows_inside_ist_hours():
    rest = make_restaurant()
    dish = make_dish()
    profile = make_profile()
    now_min = _ist_now_min()
    # window from 1h ago to 1h ahead contains now (overnight-safe via modulo)
    start = (now_min - 60) % 1440
    end = (now_min + 60) % 1440
    rest["open_hours"] = f"{start // 60:02d}:{start % 60:02d}-{end // 60:02d}:{end % 60:02d}"

    assert commerce.restaurant_is_open_now(rest) is True
    cart = commerce.add_to_cart(empty_cart(), dish, 1, "add", profile, rest)
    assert cart["items"]


def test_open_hours_overnight_window():
    rest = make_restaurant()
    # '18:00-02:00' style overnight window
    rest["open_hours"] = "18:00-02:00"
    # just verify parser + function don't crash and flag still respected
    assert commerce._parse_open_hours("18:00-02:00") == (1080, 120)
    rest["is_open"] = False
    assert commerce.restaurant_is_open_now(rest) is False
