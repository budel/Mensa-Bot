"""Tests for burger.py (Street Gourmet food truck).

Note: ``isBurgerDay`` currently always returns False (the weekday check is
commented out in burger.py:138), so getBurgerMenu yields an empty menu.
These tests pin that current behaviour plus the static BurgerMenu content.
"""

import datetime

from burger import BURGER_URL, BurgerMenu, getBurgerMenu, isBurgerDay

MONDAY = datetime.date(2026, 12, 7)
TUESDAY = datetime.date(2026, 12, 8)


def test_is_burger_day_is_currently_disabled():
    for weekday in range(7):
        day = MONDAY + datetime.timedelta(days=weekday)
        assert isBurgerDay(day) is False


def test_get_burger_menu_is_empty_while_disabled():
    for day in (MONDAY, TUESDAY):
        menu = getBurgerMenu(day)
        assert menu.is_empty()
        assert menu.title == "Foodtruck"
        assert menu.url == BURGER_URL


def test_burger_menu_static_content():
    menu = BurgerMenu(MONDAY, "Foodtruck", BURGER_URL)
    names = [i.name for i in menu.items]
    assert names[0] == "Cheeseburger"
    assert names[1] == "Double Cheese & Bacon"
    assert names[-1] == "Süßkartoffelpommes"
    assert all(i.date == MONDAY for i in menu.items)
    assert menu.items[0].price == "9,00 €"

    veggie = {i.name for i in menu.items if i.vegetarian}
    assert veggie == {
        "Falafel Burger",
        "Kiwi Halloumi Burger",
        "Jackfruit Burger",
        "Planty of Chicken Burger",
        "Rustic Fries",
        "Süßkartoffelpommes",
    }
    assert not any(i.vegan for i in menu.items)


def test_burger_menu_str_shows_special_and_prices():
    html = str(BurgerMenu(MONDAY, "Foodtruck", BURGER_URL))
    assert "Special Menü" in html
    assert "15,00 €" in html  # special menu incl. drink
    assert "Cheeseburger" in html
    assert "9,00 €" in html
