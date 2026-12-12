"""Tests for parse_menus.parse_week (the weekly menus.json generator).

All six providers are monkeypatched; parse_week writes to
``<dir of parse_menus.__file__>/public/menus.json``, so __file__ is pointed
at a tmp dir to avoid touching the real public/menus.json.
"""

import datetime
import json

import parse_menus
from menu import Menu

PROVIDERS = [
    "getMFCMenu",
    "getMensaMenu",
    "getCafeteriaMenu",
    "getBitsBytesMenu",
    "getUKSHMenu",
    "getBurgerMenu",
]
EXPECTED_TITLES = [
    "MFC Cafeteria",
    "Studenten Mensa",
    "Studenten Cafeteria",
    "Bits + Bytes",
    "UKSH Bistro",
    "Foodtruck",
]


def install_fakes(monkeypatch, tmp_path, calls):
    for name, title in zip(PROVIDERS, EXPECTED_TITLES):
        def make_fake(title=title, name=name):
            def fake(day):
                calls.append((name, day))
                menu = Menu(title, "https://example.org/" + title)
                menu.add_item("Gericht", "1,00 €", day)
                return menu
            return fake
        monkeypatch.setattr(parse_menus, name, make_fake())
    (tmp_path / "public").mkdir()
    monkeypatch.setattr(parse_menus, "__file__", str(tmp_path / "parse_menus.py"))


def test_parse_week_generates_ten_weekdays_six_providers_each(monkeypatch, tmp_path):
    calls = []
    install_fakes(monkeypatch, tmp_path, calls)
    wednesday = datetime.date(2026, 12, 9)  # Monday of that week: Dec 7

    menus_file = parse_menus.parse_week(wednesday)

    data = json.loads(menus_file.read_text(encoding="utf-8"))
    assert len(data) == 10  # this week + next week, Mon-Fri each
    for daily in data:
        assert [m["title"] for m in daily] == EXPECTED_TITLES
        for menu in daily:
            assert len(menu["items"]) == 1
            weekday = datetime.date.fromisoformat(menu["items"][0]["date"]).weekday()
            assert weekday < 5  # weekends are skipped
    assert len(calls) == 60
    first_monday = min(day for _, day in calls)
    last_day = max(day for _, day in calls)
    assert first_monday == datetime.date(2026, 12, 7)
    assert last_day == datetime.date(2026, 12, 18)


def test_parse_week_on_sunday_starts_previous_monday(monkeypatch, tmp_path):
    calls = []
    install_fakes(monkeypatch, tmp_path, calls)
    sunday = datetime.date(2026, 12, 13)
    parse_menus.parse_week(sunday)
    assert min(day for _, day in calls) == datetime.date(2026, 12, 7)
