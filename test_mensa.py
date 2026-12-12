"""Tests for mensa.py (Studentenwerk SH providers).

``mensa.fetch_mensa`` (the Rust-backed fetcher) is monkeypatched, so these
run offline. The fake payload mirrors the real API shape consumed by
``mensa.getMenu``: location.code / date / language.code / name /
price{...} / vegetarian / vegan.
"""

import datetime
import json
import locale

import pytest

import mensa

TODAY = datetime.date(2026, 12, 7)


def meal(location="HL_ME", date="2026-12-07", language="de", name="Tomatensuppe",
         prices=(2.50, 4.50, 5.20), vegetarian=False, vegan=False):
    keys = ("students", "staff", "guests")
    return {
        "location": {"code": location},
        "date": date,
        "language": {"code": language},
        "name": name,
        "price": dict(zip(keys, prices)),
        "vegetarian": vegetarian,
        "vegan": vegan,
    }


def stub_fetch(monkeypatch, payload):
    monkeypatch.setattr(mensa, "fetch_mensa", lambda: json.dumps(payload))


class TestGetMenu:
    def test_filters_by_location_date_and_german(self, monkeypatch):
        stub_fetch(monkeypatch, [
            meal(name="Mensa heute"),
            meal(location="HL_CA", name="Cafeteria heute"),
            meal(location="HL_ME", date="2026-12-08", name="Mensa morgen"),
            meal(location="HL_ME", language="en", name="Mensa EN"),
            meal(location="XX", name="Woanders"),
        ])
        menu = mensa.getMenu(TODAY, "Studenten Mensa", "HL_ME", mensa.MENSA_URL)
        assert [i.name for i in menu.items] == ["Mensa heute"]
        assert menu.title == "Studenten Mensa"
        assert menu.url == mensa.MENSA_URL

    def test_provider_wrappers_use_their_location(self, monkeypatch):
        stub_fetch(monkeypatch, [
            meal(location="HL_ME", name="Mensa"),
            meal(location="HL_CA", name="Cafeteria"),
            meal(location="HL_BB", name="BitsBytes"),
        ])
        assert [i.name for i in mensa.getMensaMenu(TODAY).items] == ["Mensa"]
        assert [i.name for i in mensa.getCafeteriaMenu(TODAY).items] == ["Cafeteria"]
        assert [i.name for i in mensa.getBitsBytesMenu(TODAY).items] == ["BitsBytes"]
        assert mensa.getBitsBytesMenu(TODAY).url == mensa.BB_URL
        assert mensa.getMensaMenu(TODAY).title == "Studenten Mensa"
        assert mensa.getCafeteriaMenu(TODAY).title == "Studenten Cafeteria"

    def test_prices_and_dietary_flags_are_carried_over(self, monkeypatch):
        pytest.importorskip("locale")  # formatPrice needs en_US.UTF-8, see below
        stub_fetch(monkeypatch, [meal(vegetarian=True, vegan=False)])
        try:
            item = mensa.getMensaMenu(TODAY).items[0]
        except locale.Error:
            pytest.skip("en_US.UTF-8 locale not available")
        assert item.price == "2.50 € / 4.50 € / 5.20 €"
        assert item.vegetarian is True and item.vegan is False
        assert item.date == TODAY

    def test_all_zero_prices_become_empty_string(self, monkeypatch):
        try:
            locale.setlocale(locale.LC_ALL, "en_US.UTF-8")
        except locale.Error:
            pytest.skip("en_US.UTF-8 locale not available")
        stub_fetch(monkeypatch, [meal(prices=(0, 0, 0))])
        assert mensa.getMensaMenu(TODAY).items[0].price == ""

    def test_fetch_failure_yields_single_error_item(self, monkeypatch):
        def boom():
            raise RuntimeError("network down")
        monkeypatch.setattr(mensa, "fetch_mensa", boom)
        menu = mensa.getMensaMenu(TODAY)
        assert len(menu.items) == 1
        assert mensa.MENSA_URL in menu.items[0].name
        assert menu.title == "Studenten Mensa"

    def test_malformed_payload_yields_error_item(self, monkeypatch):
        monkeypatch.setattr(mensa, "fetch_mensa", lambda: "not json {")
        menu = mensa.getMensaMenu(TODAY)
        assert len(menu.items) == 1
        assert mensa.MENSA_URL in menu.items[0].name

    def test_no_meals_that_day_is_empty_not_error(self, monkeypatch):
        stub_fetch(monkeypatch, [meal(date="2026-12-25", name="Weihnachten")])
        assert mensa.getMensaMenu(TODAY).is_empty()


class TestFormatPrice:
    def test_format_price(self):
        try:
            assert mensa.formatPrice(2.5) == "2.50 €"
            assert mensa.formatPrice(0) == "0.00 €"
        except locale.Error:
            pytest.skip("en_US.UTF-8 locale not available")
