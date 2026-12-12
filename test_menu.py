"""Tests for menu.Menu / menu.MenuItem (pure data structures, no I/O)."""

import datetime

import pytest

from menu import Menu, MenuItem

DATE = datetime.date(2026, 12, 7)


def make_item(name="Tomatensuppe", price="2,50 €", **kwargs):
    kwargs.setdefault("vegetarian", False)
    kwargs.setdefault("vegan", False)
    return MenuItem(name, price, DATE, **kwargs)


class TestMenuItemStr:
    def test_meat_dish_has_no_icon(self):
        assert str(make_item()) == " Tomatensuppe<br>2,50 €"

    def test_vegetarian_leaf_icon(self):
        assert str(make_item(vegetarian=True)).startswith("&#127793;")

    def test_vegan_carrot_icon_takes_precedence_over_vegetarian(self):
        item = make_item(vegetarian=True, vegan=True)
        assert str(item).startswith("&#129365;")
        assert "&#127793;" not in str(item)

    def test_vegan_only(self):
        assert str(make_item(vegan=True)).startswith("&#129365;")

    def test_flags(self):
        assert make_item(vegetarian=True).is_vegetarian()
        assert not make_item().is_vegan()
        assert make_item(vegan=True).is_vegan()


class TestMenuItemEqualityAndOrder:
    def test_is_same_ignores_date_and_flags(self):
        a = make_item()
        b = MenuItem("Tomatensuppe", "2,50 €", datetime.date(2027, 1, 1), True, True)
        assert a.is_same(b)

    def test_is_same_requires_name_and_price(self):
        assert not make_item().is_same(make_item(name="Andere"))
        assert not make_item().is_same(make_item(price="9,99 €"))

    def test_ordering_is_by_name(self):
        items = [make_item("Zander"), make_item("Aubergine"), make_item("Möhre")]
        assert [i.name for i in sorted(items)] == ["Aubergine", "Möhre", "Zander"]


class TestMenuItemDictRoundtrip:
    def test_to_dict(self):
        assert make_item(vegetarian=True).to_dict() == {
            "name": "Tomatensuppe",
            "price": "2,50 €",
            "vegetarian": True,
            "vegan": False,
            "date": "2026-12-07",
        }

    def test_from_dict_roundtrip(self):
        # Canonical type is datetime.date (all producers pass dates,
        # menus.json stores "YYYY-MM-DD"); no datetime/str day values.
        item = MenuItem("Suppe", "1,00 €", datetime.date(2026, 12, 7), True, False)
        restored = MenuItem.from_dict(item.to_dict())
        assert restored.name == item.name
        assert restored.price == item.price
        assert restored.vegetarian is True
        assert restored.vegan is False
        assert isinstance(restored.date, datetime.date)
        assert restored.to_dict()["date"] == "2026-12-07"


class TestMenu:
    def test_empty_then_non_empty(self):
        menu = Menu("Mensa", "https://example.org")
        assert menu.is_empty()
        menu.add_item("Suppe", "2,50 €", DATE)
        assert not menu.is_empty()

    def test_add_item_defaults_to_meat(self):
        menu = Menu()
        menu.add_item("Suppe", "", DATE)
        item = menu.items[0]
        assert not item.vegetarian and not item.vegan
        assert item.date == DATE

    def test_str_renders_header_and_items(self):
        menu = Menu("Studenten Mensa", "https://example.org/mensa")
        menu.add_item("Suppe", "2,50 €", DATE)
        html = str(menu)
        assert "<h2><a href=https://example.org/mensa>Studenten Mensa</a></h2>" in html
        assert "<li> Suppe<br>2,50 €" in html

    def test_has_and_remove_item(self):
        menu = Menu()
        menu.add_item("Suppe", "2,50 €", DATE)
        menu.add_item("Suppe", "2,50 €", DATE)  # duplicate
        assert menu.has_item(make_item(name="Suppe"))
        menu.remove_item(make_item(name="Suppe"))
        assert len(menu.items) == 1  # only the first match is removed
        menu.remove_item(make_item(name="Gibt es nicht"))  # no-op, no error
        assert len(menu.items) == 1
        assert not menu.has_item(make_item(name="Gibt es nicht"))

    def test_is_same_ignores_item_order(self):
        # Ported intent of the old test_check_for_updates_with_different_order:
        # a reordered day's menu must not count as a change.
        a = Menu("Mensa", "https://example.org")
        a.add_item("Bratwurst", "3,00 €", DATE)
        a.add_item("Aubergine", "2,00 €", DATE)
        b = Menu("Mensa", "https://example.org")
        b.add_item("Aubergine", "2,00 €", DATE)
        b.add_item("Bratwurst", "3,00 €", DATE)
        assert a.is_same(b)

    @pytest.mark.parametrize(
        "mutate",
        [
            lambda m: setattr(m, "title", "Andere"),
            lambda m: setattr(m, "url", "https://andere.example.org"),
            lambda m: m.add_item("Extra", "", DATE),
            lambda m: m.items.__setitem__(
                0, MenuItem("Ganz anders", "9,99 €", DATE, False, False)
            ),
        ],
    )
    def test_is_same_detects_differences(self, mutate):
        a = Menu("Mensa", "https://example.org")
        a.add_item("Bratwurst", "3,00 €", DATE)
        b = Menu("Mensa", "https://example.org")
        b.add_item("Bratwurst", "3,00 €", DATE)
        mutate(b)
        assert not a.is_same(b)

    def test_dict_roundtrip(self):
        menu = Menu("Mensa", "https://example.org")
        menu.add_item("Suppe", "2,50 €", DATE, vegetarian=True)
        menu.add_item("Salat", "", DATE, vegan=True)
        restored = Menu.from_dict(menu.to_dict())
        assert restored.is_same(menu)
        # dates survive as date objects, so to_dict works again (regression)
        assert restored.to_dict() == menu.to_dict()
        assert all(isinstance(i.date, datetime.date) for i in restored.items)

    def test_from_dict_accepts_json_shape_with_string_dates(self):
        # Shape written to public/menus.json by parse_menus.parse_week
        data = {
            "title": "Studenten Mensa",
            "url": "https://example.org",
            "items": [
                {
                    "name": "Suppe",
                    "price": "2,50 €",
                    "vegetarian": True,
                    "vegan": False,
                    "date": "2026-12-07",
                }
            ],
        }
        menu = Menu.from_dict(data)
        assert menu.items[0].date == datetime.date(2026, 12, 7)
