import datetime
import json
import pathlib
import logging
from urllib.request import urlopen

logger = logging.getLogger(__name__)
logging.basicConfig(
    filename="parse_menus.log", encoding="utf-8", filemode="w+", level=logging.DEBUG
)

from burger import getBurgerMenu
from mensa import getBitsBytesMenu, getCafeteriaMenu, getMensaMenu
from uksh import getMFCMenu, getUKSHMenu

PREVIOUS_MENUS_URL = "https://budel.github.io/Mensa-Bot/menus.json"


def fetch_previous_menus(url=PREVIOUS_MENUS_URL):
    """Fetch the previously deployed menus.json, indexed for merging."""
    try:
        with urlopen(url, timeout=30) as response:
            data = json.load(response)
        if not isinstance(data, list):
            raise ValueError(f"expected a list, got {type(data).__name__}")
    except Exception as e:
        logger.warning(f"Could not fetch previous menus from {url}: {e}")
        return {}

    previous_by_date_and_title = {}
    for daily_menus in data:
        if not isinstance(daily_menus, list):
            continue
        for menu_dict in daily_menus:
            if not isinstance(menu_dict, dict) or not menu_dict.get("items"):
                continue
            first_item = menu_dict["items"][0]
            date_str = first_item.get("date") if isinstance(first_item, dict) else None
            title = menu_dict.get("title")
            if date_str and title:
                previous_by_date_and_title[(date_str, title)] = menu_dict
    return previous_by_date_and_title


def merge_with_previous(days, previous_by_date_and_title):
    """Keep previously published menus where the fresh parse found nothing. """
    kept = 0
    for day, menus_per_day in days:
        for i, menu_dict in enumerate(menus_per_day):
            if menu_dict.get("items"):
                continue
            previous = previous_by_date_and_title.get(
                (day.isoformat(), menu_dict.get("title"))
            )
            if previous is not None:
                logger.warning(
                    f"Keeping previous menu for {menu_dict.get('title')!r} "
                    f"on {day}: fresh parse returned no items"
                )
                menus_per_day[i] = previous
                kept += 1
    if kept:
        logger.warning(f"Kept {kept} previous menu(s) because the fresh parse was empty")
    return days


def parse_week(today=datetime.date.today()):
    monday = today - datetime.timedelta(days=today.weekday())
    menus_file = pathlib.Path(__file__).parent.resolve() / "public" / f"menus.json"

    # fetch from the Internet
    previous_by_date_and_title = fetch_previous_menus()
    days = []
    for i in range(14):  # This and next week
        day = monday + datetime.timedelta(days=i)
        if day.weekday() >= 5:  # Skip weekends
            continue
        menus_per_day = []
        for menu_fn in [
            getMFCMenu,
            getMensaMenu,
            getCafeteriaMenu,
            getBitsBytesMenu,
            getUKSHMenu,
            getBurgerMenu,
        ]:
            menu = menu_fn(day)
            menus_per_day.append(menu)
        days.append((day, [menu.to_dict() for menu in menus_per_day]))

    merge_with_previous(days, previous_by_date_and_title)
    menu_list = [menus_per_day for _, menus_per_day in days]

    with open(menus_file, "w", encoding="utf-8") as f:
        json.dump(menu_list, f, indent=2, ensure_ascii=False)

    return menus_file


if __name__ == "__main__":
    parse_week()
