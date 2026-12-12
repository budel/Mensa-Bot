"""Tests for mensa_bot.parse_menu.

Successor of the removed test_correction.py (which imported the deleted
``check_for_updates`` and compared against a stale public/menus.json
snapshot). Change detection now lives in menu.Menu.is_same (test_menu.py);
here we test that only today's non-empty menus end up in the message.
"""

import datetime

from menu import Menu
from mensa_bot import parse_menu

TODAY = datetime.date.today()
YESTERDAY = TODAY - datetime.timedelta(days=1)


def menu_dict(title, date, items=(("Tomatensuppe", "2,50 €"),)):
    menu = Menu(title, "https://example.org/" + title)
    for name, price in items:
        menu.add_item(name, price, date)
    return menu.to_dict()


class FakeMessage:
    def __init__(self):
        self.sections = []

    def addSection(self, text):
        self.sections.append(text)


def test_only_todays_non_empty_menus_are_added():
    all_menus = [
        [menu_dict("Gestern", YESTERDAY)],
        [
            menu_dict("Heute voll", TODAY),
            menu_dict("Heute leer", TODAY, items=()),
        ],
    ]
    message = FakeMessage()
    parse_menu(message, all_menus)
    assert len(message.sections) == 1
    assert "Heute voll" in message.sections[0]
    assert "Tomatensuppe" in message.sections[0]


def test_no_menu_today_adds_nothing():
    message = FakeMessage()
    parse_menu(message, [[menu_dict("Gestern", YESTERDAY)]])
    assert message.sections == []


def test_accepts_plain_json_dicts_with_string_dates():
    # As loaded from the deployed menus.json: dates are ISO strings and
    # Menu.from_dict must turn them back into dates (regression).
    data = [
        [
            {
                "title": "Studenten Mensa",
                "url": "https://example.org",
                "items": [
                    {
                        "name": "Suppe",
                        "price": "2,50 €",
                        "vegetarian": False,
                        "vegan": False,
                        "date": TODAY.isoformat(),
                    }
                ],
            }
        ]
    ]
    message = FakeMessage()
    parse_menu(message, data)
    assert len(message.sections) == 1
    assert "Suppe" in message.sections[0]
