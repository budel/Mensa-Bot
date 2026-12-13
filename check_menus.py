import datetime
import json
import logging
import os
import pathlib
import sys

logger = logging.getLogger(__name__)
logging.basicConfig(
    filename="check_menus.log", encoding="utf-8", filemode="w+", level=logging.INFO
)

from dotenv import load_dotenv

from message import Message

MENUS_FILE = pathlib.Path(__file__).parent.resolve() / "public" / "menus.json"

# Disable Foodtruck
EXCLUDED_TITLES = {"Foodtruck"}

WEEKDAYS_DE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag"]


def main(menus_file=MENUS_FILE):
    load_dotenv()
    webhook = os.getenv("ALERT_WEBHOOK", "")

    with open(menus_file, encoding="utf-8") as f:
        all_menus = json.load(f)

    empty_menus = find_empty_menus(all_menus)
    if empty_menus:
        text = build_alert_text(empty_menus)
        logger.warning(f"Empty menus this week: {empty_menus}")

        try:
            message = Message(webhook)
            message.addSection(text)
            message.send()
        except Exception as e:
            logger.error(f"Failed to send Teams alert: {e}")
    else:
        logger.info("No empty menus in the current week.")


def find_empty_menus(all_menus):
    today = datetime.date.today()
    monday = today - datetime.timedelta(days=today.weekday())

    empty = []
    # Check only first week
    for day_index, daily_menus in enumerate(all_menus[:5]):
        day = monday + datetime.timedelta(days=day_index)
        for menu_dict in daily_menus:
            title = menu_dict.get("title", "")
            if title in EXCLUDED_TITLES:
                continue
            if not menu_dict.get("items"):
                empty.append((day, title))
    return empty


def build_alert_text(empty_menus):
    lines = [
        "<h2>⚠ Leere Speisepläne in dieser Woche</h2><ul>",
    ]
    for day, title in empty_menus:
        lines.append(f"<li>{WEEKDAYS_DE[day.weekday()]}, {day.isoformat()}: {title}</li>")
    lines.append("</ul>")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
