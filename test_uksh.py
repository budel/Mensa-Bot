"""Tests for uksh.py (MFC Cafeteria / UKSH Bistro PDF parsing).

Replaces the old test_parser.py, which used the pre-refactor API
(MFC_WIDTH/MFC_HEIGHT/... constants and the old parse_pdf/find_pdf
signatures) and had no assertions. Network access is mocked; the one
integration test parses the committed, already-cropped sample PDFs
(menu_*_51_prepped.pdf) and is fully offline.
"""

import datetime
import re
from pathlib import Path

import numpy as np
import pytest

import uksh
from menu import Menu

REPO = Path(__file__).parent
MONDAY_KW51 = datetime.date(2026, 12, 14)  # Monday of ISO week 51


# ---------------------------------------------------------------- helpers

def test_mode_picks_most_frequent_value():
    assert uksh.mode(np.array([3, 3, 1, 2])) == 3


def test_get_weekday_boundaries_applies_strict_threshold():
    boundaries = [(0, 49), (50, 101), (200, 250)]  # widths 49, 51, 50
    assert uksh.get_weekday_boundaries(boundaries, 50) == [(50, 101)]


def test_detect_boundaries_logo_artefact_is_not_a_boundary():
    # Column-constant profile (width 1000): cell background 200, a single
    # 5px white separator at 300, then repeated white excursions inside
    # the second cell from 602 on (as the BIO/vegan logos produce when
    # they flip the per-column mode). Only the separator is a boundary;
    # the second cell must extend to the image edge.
    segments = [(0, 300, 200), (300, 305, 255), (305, 600, 200),
                (600, 603, 255), (603, 608, 200), (608, 611, 255),
                (611, 616, 200), (616, 619, 255), (619, 1000, 200)]
    image = np.full((40, 1000), 255, np.uint8)
    for start, end, value in segments:
        image[:, start:end] = value
    assert uksh.detect_boundaries(image, 0) == [(0, 300), (300, 999)]


def test_is_predominantly_white():
    image = np.full((100, 100), 255, np.uint8)
    image[40:60] = 0
    assert uksh.is_predominantly_white(image, 1, 0, 40)      # white band
    assert not uksh.is_predominantly_white(image, 1, 40, 60)  # black band
    assert uksh.is_predominantly_white(image.T.copy(), 0, 0, 40)


def banded_image(axis_size=500, bands=5):
    image = np.full((axis_size, 200), 255, np.uint8)
    for i in range(bands):
        start = i * (axis_size // bands) + 10
        image[start:start + 40] = 0
    return image


def test_detect_boundaries_rows_and_cols():
    image = banded_image()
    rows = uksh.detect_boundaries(image, 1)
    assert len(rows) == 5
    assert rows[0][0] == 10
    assert rows[-1][1] == image.shape[0] - 1
    col_image = np.full((200, 500), 255, np.uint8)
    for i in range(5):
        start = i * 100 + 10
        col_image[:, start:start + 40] = 0
    cols = uksh.detect_boundaries(col_image, 0)
    assert len(cols) == 5
    assert cols[0][0] == 10


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Montag\nTomatensuppe\n", ["Tomatensuppe"]),
        ("Speiseplan MFC Cafeteria\nCampus Lübeck\nSuppe", ["Suppe"]),
        ("-\n\nPasta\nÖffnungszeiten\n12.12.2026", ["Pasta"]),
        ("Vegetarisch\nVeggiepfanne", ["Veggiepfanne"]),
        ("Änderungen vorbehalten\nSalat", ["Salat"]),
        ("                 g\nBergkäsenocken", ["Bergkäsenocken"]),
    ],
)
def test_filter_text(raw, expected):
    assert uksh.filter_text(raw) == expected


# ---------------------------------------------------------------- find_pdf

class FakeResponse:
    def __init__(self, status_code, text=""):
        self.status_code = status_code
        self.text = text


PAGE_HTML = """
<html><body>
<a href="/media/KW+51+Speiseplan+MFC.pdf">diese Woche</a>
<a href="/media/KW+52+Speiseplan+MFC.pdf">nächste Woche</a>
<a href="/media/sonstiges.pdf">sonstiges</a>
</body></html>
"""


@pytest.fixture(autouse=True)
def _clear_find_pdf_cache():
    # some tests monkeypatch uksh.find_pdf with a plain lambda
    getattr(uksh.find_pdf, "cache_clear", lambda: None)()
    yield
    getattr(uksh.find_pdf, "cache_clear", lambda: None)()


def stub_http(monkeypatch, response):
    monkeypatch.setattr(
        uksh.requests, "get", lambda url, impersonate=None, timeout=None: response
    )


def test_find_pdf_picks_matching_week(monkeypatch):
    stub_http(monkeypatch, FakeResponse(200, PAGE_HTML))
    assert uksh.find_pdf(uksh.MFC_URL, 51) == (
        "https://www.uksh.de/media/KW+51+Speiseplan+MFC.pdf"
    )
    uksh.find_pdf.cache_clear()
    assert uksh.find_pdf(uksh.MFC_URL, 52) == (
        "https://www.uksh.de/media/KW+52+Speiseplan+MFC.pdf"
    )
    uksh.find_pdf.cache_clear()
    assert uksh.find_pdf(uksh.MFC_URL, 5) is None  # no KW+05 link on the page


def test_find_pdf_non_200_and_empty_page(monkeypatch):
    stub_http(monkeypatch, FakeResponse(404, PAGE_HTML))
    assert uksh.find_pdf(uksh.MFC_URL, 51) is None
    uksh.find_pdf.cache_clear()
    stub_http(monkeypatch, FakeResponse(200, "<html>keine PDFs</html>"))
    assert uksh.find_pdf(uksh.MFC_URL, 51) is None


# ---------------------------------------------------------------- createMenu

def test_create_menu_without_pdf_returns_empty_menu_with_original_url(monkeypatch):
    # Regression: the fallback used to store url=None (the find_pdf result),
    # which landed as "url": null in public/menus.json.
    monkeypatch.setattr(uksh, "find_pdf", lambda url, kw: None)
    menu = uksh.createMenu("MFC Cafeteria", uksh.MFC_URL, MONDAY_KW51, price_on_lhs=True)
    assert menu.is_empty()
    assert menu.title == "MFC Cafeteria"
    assert menu.url == uksh.MFC_URL


def test_create_menu_success_path(monkeypatch):
    monkeypatch.setattr(uksh, "find_pdf", lambda url, kw: "https://www.uksh.de/m.pdf")
    monkeypatch.setattr(uksh, "prepare_pdf", lambda url, filename: "prepped.pdf")

    def fake_parse(today, menu, price_on_lhs, filename):
        menu.add_item("Tomatensuppe", "€2,50 / €3,50", today)
        return menu

    monkeypatch.setattr(uksh, "parse_pdf", fake_parse)
    menu = uksh.createMenu("UKSH Bistro", uksh.UKSH_URL, MONDAY_KW51, price_on_lhs=True)
    assert menu.url == "https://www.uksh.de/m.pdf"
    assert [i.name for i in menu.items] == ["Tomatensuppe"]


def test_create_menu_download_failure_returns_empty_menu(monkeypatch):
    monkeypatch.setattr(uksh, "find_pdf", lambda url, kw: "https://www.uksh.de/m.pdf")

    def boom(url, filename):
        raise RuntimeError("download failed")

    monkeypatch.setattr(uksh, "prepare_pdf", boom)
    menu = uksh.createMenu("MFC Cafeteria", uksh.MFC_URL, MONDAY_KW51, price_on_lhs=True)
    assert menu.is_empty()
    assert menu.url == uksh.MFC_URL


# ---------------------------------------------------------------- parse_pdf (offline integration)

PRICE_RE = re.compile(r"€\d+,\d+")


@pytest.mark.parametrize(
    "title,filename",
    [
        ("MFC Cafeteria", "menu_MFC Cafeteria_51_prepped.pdf"),
        ("UKSH Bistro", "menu_UKSH Bistro_51_prepped.pdf"),
    ],
)
def test_parse_pdf_on_committed_sample_monday(title, filename):
    pdf = REPO / filename
    if not pdf.exists():
        pytest.skip(f"sample PDF {filename} not in repo")
    menu = uksh.parse_pdf(
        MONDAY_KW51, Menu(title, "https://example.org"), True, filename=str(pdf)
    )
    assert len(menu.items) == 3
    names = [" ".join(i.name.split()) for i in menu.items]
    assert all(not n.startswith("g ") for n in names)
    assert any("Hähnchen Cordon Bleu" in n for n in names)
    assert any("Königsberger Klopse" in n for n in names)
    # exactly the veggie column (index 2, veggie_index default) is vegetarian
    vegetarian = [n for n, i in zip(names, menu.items) if i.vegetarian]
    assert len(vegetarian) == 1
    assert "Bergkäsenocken" in vegetarian[0]
    assert all(PRICE_RE.search(i.price) for i in menu.items)
    assert all(i.date == MONDAY_KW51 for i in menu.items)
    # Monday's dishes carry no vegan logo.
    assert not any(i.vegan for i in menu.items)


@pytest.mark.parametrize(
    "text,expected",
    [
        ("€ 6,50  / € 8,65                      kcal 1009 / kJ 4224", "€6,50 / €8,65"),
        ("€ 6,50 /€ 8,65", "€6,50 / €8,65"),  # UKSH Bistro layout
        ("€9,40 / €12,50", "€9,40 / €12,50"),
        ("kcal 1009 / kJ 4224", None),
        ("", None),
        (None, None),
    ],
)
def test_price_from_text(text, expected):
    assert uksh.price_from_text(text) == expected


def test_get_price_returns_empty_instead_of_unvalidated_ocr_garbage(monkeypatch):
    # Regression 2026-12-18: Netto read "€650/€8,65" (comma lost, regex
    # failed), then the unvalidated Legacy result "5587 / €8,55" was
    # published as the Schmorgulasch price. No candidate matching the
    # price pattern must yield "" rather than garbage digits.
    replies = iter(["€650/€8,65\n", "5587/€8,55\n", "€650/€865\n", "5587/€8,55\n"])
    monkeypatch.setattr(
        uksh.pytesseract, "image_to_string", lambda *a, **kw: next(replies)
    )
    from PIL import Image

    assert uksh.get_price(Image.new("L", (100, 60)), (0, 100), (0, 60), True) == ""


def test_get_price_accepts_canonical_ocr_match_and_trims_newline(monkeypatch):
    monkeypatch.setattr(
        uksh.pytesseract,
        "image_to_string",
        lambda *a, **kw: "€ 6,50 / € 8,65\n",
    )
    from PIL import Image

    assert (
        uksh.get_price(Image.new("L", (100, 60)), (0, 100), (0, 60), True)
        == "€6,50 / €8,65"
    )


@pytest.mark.parametrize(
    "title,filename",
    [
        ("MFC Cafeteria", "menu_MFC Cafeteria_51_prepped.pdf"),
        ("UKSH Bistro", "menu_UKSH Bistro_51_prepped.pdf"),
    ],
)
@pytest.mark.parametrize(
    "day,vegan_name",
    [
        (datetime.date(2026, 12, 15), "Pilzgulasch"),      # Tuesday
        (datetime.date(2026, 12, 17), "Kürbis-Lauchcurry"),  # Thursday
    ],
)
def test_parse_pdf_detects_vegan_symbol(title, filename, day, vegan_name):
    pdf = REPO / filename
    if not pdf.exists():
        pytest.skip(f"sample PDF {filename} not in repo")
    menu = uksh.parse_pdf(day, Menu(title, "https://example.org"), True, filename=str(pdf))
    vegan = [i.name for i in menu.items if i.vegan]
    assert len(vegan) == 1
    assert vegan_name in vegan[0]


@pytest.mark.parametrize(
    "title,filename",
    [
        ("MFC Cafeteria", "menu_MFC Cafeteria_51_prepped.pdf"),
        ("UKSH Bistro", "menu_UKSH Bistro_51_prepped.pdf"),
    ],
)
def test_parse_pdf_friday_schmorgulasch_price(title, filename):
    # Regression: on Fri 2026-12-18 the MFC price was published as
    # "5587 / €8,55" although the PDF says € 6,50 / € 8,65.
    pdf = REPO / filename
    if not pdf.exists():
        pytest.skip(f"sample PDF {filename} not in repo")
    menu = uksh.parse_pdf(
        datetime.date(2026, 12, 18),
        Menu(title, "https://example.org"),
        True,
        filename=str(pdf),
    )
    schmorgulasch = [i for i in menu.items if "Schmorgulasch" in i.name]
    assert len(schmorgulasch) == 1
    assert schmorgulasch[0].price == "€6,50 / €8,65"
    assert all(i.price == i.price.strip() for i in menu.items)
