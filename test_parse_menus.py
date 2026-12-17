"""Tests for parse_menus.parse_week (the weekly menus.json generator).

All six providers are monkeypatched; parse_week writes to
``<dir of parse_menus.__file__>/public/menus.json``, so __file__ is pointed
at a tmp dir to avoid touching the real public/menus.json.
"""

import datetime
import io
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


def index_previous_menus(previous_menus):
    """Mimic fetch_previous_menus(): raw menus.json -> {(date, title): menu}."""
    index = {}
    for daily_menus in previous_menus or []:
        for menu_dict in daily_menus:
            if menu_dict.get("items"):
                index[(menu_dict["items"][0]["date"], menu_dict["title"])] = menu_dict
    return index


def install_fakes(monkeypatch, tmp_path, calls, previous_menus=None, empty_titles=()):
    def fake_fetch_previous():
        calls.append(("fetch_previous_menus", None))
        return index_previous_menus(previous_menus)

    monkeypatch.setattr(parse_menus, "fetch_previous_menus", fake_fetch_previous)
    for name, title in zip(PROVIDERS, EXPECTED_TITLES):
        def make_fake(title=title, name=name):
            def fake(day):
                calls.append((name, day))
                menu = Menu(title, "https://example.org/" + title)
                if title not in empty_titles:
                    menu.add_item("Gericht", "1,00 €", day)
                return menu
            return fake
        monkeypatch.setattr(parse_menus, name, make_fake())
    (tmp_path / "public").mkdir()
    monkeypatch.setattr(parse_menus, "__file__", str(tmp_path / "parse_menus.py"))


def previous_menu(title, date_str, name="Altes Gericht"):
    return {
        "title": title,
        "url": "https://example.org/previous/" + title,
        "items": [
            {
                "name": name,
                "price": "9,99 €",
                "vegetarian": False,
                "vegan": False,
                "date": date_str,
            }
        ],
    }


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
    provider_calls = [(n, d) for n, d in calls if d is not None]
    assert len(provider_calls) == 60
    first_monday = min(day for _, day in provider_calls)
    last_day = max(day for _, day in provider_calls)
    assert first_monday == datetime.date(2026, 12, 7)
    assert last_day == datetime.date(2026, 12, 18)


def test_parse_week_on_sunday_starts_previous_monday(monkeypatch, tmp_path):
    calls = []
    install_fakes(monkeypatch, tmp_path, calls)
    sunday = datetime.date(2026, 12, 13)
    parse_menus.parse_week(sunday)
    assert min(day for _, day in calls if day is not None) == datetime.date(2026, 12, 7)


def test_parse_week_keeps_previous_menu_when_fresh_parse_is_empty(monkeypatch, tmp_path):
    calls = []
    monday = "2026-12-07"
    tuesday = "2026-12-08"
    # Previous deployment, deliberately starting on Tuesday (shifted window):
    # merging must be by date+title, not by list position.
    previous = [
        [
            previous_menu("MFC Cafeteria", tuesday),
            previous_menu("Studenten Mensa", tuesday),
            previous_menu("Studenten Cafeteria", tuesday),
        ]
    ]
    install_fakes(
        monkeypatch,
        tmp_path,
        calls,
        previous_menus=previous,
        empty_titles={"MFC Cafeteria", "Studenten Mensa"},
    )

    menus_file = parse_menus.parse_week(datetime.date(2026, 12, 9))
    data = json.loads(menus_file.read_text(encoding="utf-8"))

    # Previous menus are fetched before any provider is run.
    assert calls[0] == ("fetch_previous_menus", None)

    by_title = {m["title"]: m for m in data[0]}  # Monday: no previous menu
    assert by_title["MFC Cafeteria"]["items"] == []
    assert by_title["Studenten Mensa"]["items"] == []

    by_title = {m["title"]: m for m in data[1]}  # Tuesday: kept from previous
    assert by_title["MFC Cafeteria"]["items"][0]["name"] == "Altes Gericht"
    assert by_title["Studenten Mensa"]["items"][0]["name"] == "Altes Gericht"
    # A location that parsed fine keeps its fresh menu, not the previous one.
    assert by_title["Studenten Cafeteria"]["items"][0]["name"] == "Gericht"


def test_fetch_previous_menus_returns_empty_on_failure(monkeypatch):
    def failing_urlopen(url, timeout=None):
        raise OSError("network unreachable")

    monkeypatch.setattr(parse_menus, "urlopen", failing_urlopen)
    assert parse_menus.fetch_previous_menus() == {}


def test_fetch_previous_menus_indexes_by_date_and_title(monkeypatch):
    empty = {"title": "UKSH Bistro", "url": "https://example.org/", "items": []}
    payload = json.dumps(
        [[previous_menu("MFC Cafeteria", "2026-12-07"), empty], "not-a-list"]
    ).encode()

    class FakeResponse(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(parse_menus, "urlopen", lambda url, timeout=None: FakeResponse(payload))
    # Preprocessing lives in fetch_previous_menus(): non-empty menus are
    # indexed by (date, title); empty/malformed entries are skipped.
    index = parse_menus.fetch_previous_menus()
    assert list(index) == [("2026-12-07", "MFC Cafeteria")]
    assert index[("2026-12-07", "MFC Cafeteria")]["items"][0]["name"] == "Altes Gericht"
