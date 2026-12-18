import pathlib
from logging import getLogger
import functools
from collections import namedtuple

logger = getLogger(__name__)
import calendar
import os
import re
import shutil
import time

import pymupdf
import numpy as np
import pytesseract
from curl_cffi import requests
from skimage.feature import match_template
from PIL import Image

from menu import Menu

MFC_URL = "https://www.uksh.de/ssn/Unser+Speisenangebot/Campus+L%C3%BCbeck/MFC+Cafeteria+im+UKSH_Verwaltungszentrum.html"
UKSH_URL = "https://www.uksh.de/ssn/Unser+Speisenangebot/Campus+L%C3%BCbeck/UKSH_Bistro+L%C3%BCbeck.html"


def getMFCMenu(today):
    global logger
    logger = getLogger(__name__ + "_mfc")
    logger.debug("getMFCMenu called")
    return createMenu("MFC Cafeteria", MFC_URL, today, price_on_lhs=True)


def getUKSHMenu(today):
    global logger
    logger = getLogger(__name__ + "_uksh")
    logger.debug("getUKSHMenu called")
    return createMenu("UKSH Bistro", UKSH_URL, today, price_on_lhs=True)


def createMenu(title, url, today, price_on_lhs):
    try:
        kw = today.isocalendar()[1]
        filename = f"menu_{title}_{kw}.pdf"
        pdf_url = find_pdf(url, kw)
        if pdf_url == None:
            raise FileNotFoundError(f"Could not find this week's pdf at {url}")
        menu = Menu(title, pdf_url)
        filename_prepped = prepare_pdf(pdf_url, filename)
        return parse_pdf(today, menu, price_on_lhs, filename=filename_prepped)
    except Exception as e:
        logger.debug(f"Error: {e}")
        return Menu(title, url)


@functools.cache
def find_pdf(url, kw):
    res = requests.get(url, impersonate="chrome124", timeout=30)
    if res.status_code != 200:
        return None
    pdf_link = [
        "https://www.uksh.de" + pdf_link[6:-1]
        for pdf_link in re.findall('href="[^"]+.pdf"', res.text)
        if f"KW+{kw:0>2}" in pdf_link
    ]
    logger.info(f"pdf_link for {url}: {pdf_link}")
    return pdf_link[0] if pdf_link != [] else None


def prepare_pdf(url, filename):
    logger.debug(f"prepare_pdf")
    if download_pdf(url, filename) != 200:
        raise Exception(f"Failed to download {url}")
    filename_prepped = filename.replace(".pdf", "_prepped.pdf")
    shutil.copy(filename, "tmp.pdf")
    auto_crop_pdf("tmp.pdf", filename_prepped)
    os.remove("tmp.pdf")
    return filename_prepped


@functools.cache
def download_pdf(url, filename):
    logger.debug(f"download_pdf")
    res = requests.get(url, impersonate="chrome124", timeout=30)
    with open(filename, "wb") as pdf_file:
        pdf_file.write(res.content)
    return res.status_code


def auto_crop_pdf(input_pdf, output_pdf):
    logger.debug(f"auto_crop_pdf")
    doc = pymupdf.open(input_pdf)
    for page in doc:
        # get every block of text, excluding images
        blocks = page.get_text("dict", flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]

        # Calculate minimal rect containing all text
        new_rect = pymupdf.Rect(blocks[0]["bbox"])
        for block in blocks:
            texts = [span["text"] for line in block["lines"] for span in line["spans"]]
            # ignore empty text and specific text at bottom of page
            if (not any(t.strip() for t in texts)
                or any("iss besser!" in t for t in texts)
                or any("Änderungen vorbehalten" in t for t in texts)
                or any("BIO DE-ÖKO-034" in t for t in texts)
                or any("veganes Gericht" in t for t in texts)):
                continue
            r = pymupdf.Rect(block["bbox"])
            new_rect.include_rect(r)

        # Update page cropbox
        page.set_cropbox(new_rect)
    doc.save(output_pdf)
    doc.close()


def parse_pdf(today, menu, price_on_lhs, filename="menu.pdf", dpi=300, veggie_index=2):
    logger.debug(f"parse_pdf")
    weekday = today.weekday()
    with pymupdf.open(filename) as pdf:
        assert pdf.page_count > 0
        page = pdf[0]
        pil_image = preprocessImage(page, dpi=dpi)
        rows, ys = extract_weekday_rows(pil_image)
        if len(ys) < weekday+1:
            raise Exception(f"Could not find {calendar.day_name[weekday]} in pdf")
        y = ys[weekday]
        cols, xs = extract_menu_cols(rows[weekday])
        for i, (col, x) in enumerate(zip(cols, xs)):
            # skip weekday title
            if i == 0:
                continue
            text, price, is_vegan = extract_text(
                pil_image, page, x, y, price_on_lhs, dpi=dpi
            )
            if not text:
                continue
            menu.add_item(
                " ".join(text),
                price,
                today,
                vegetarian=i == veggie_index,
                vegan=is_vegan,
            )
    return menu


def preprocessImage(page, dpi=300):
    logger.debug(f"preprocessImage {page}")
    pix = page.get_pixmap(dpi=dpi)
    image = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    # Convert the cropped image to grayscale
    gray_image = image.convert("L")
    return gray_image


def extract_weekday_rows(pil_image):
    logger.debug(f"extract_weekday_rows {pil_image}")
    row_boundaries = detect_boundaries(np.asarray(pil_image), 1)
    # Assume weekday rows to be the tallest rows, roughly the same size
    tallest_row = max(end - start for start, end in row_boundaries)
    biggest_rows = sorted(get_weekday_boundaries(row_boundaries, tallest_row * 0.7))
    return [
        pil_image.crop((0, upper, pil_image.width, lower))
        for (upper, lower) in biggest_rows
    ], biggest_rows


def extract_menu_cols(row):
    logger.debug(f"extract_menu_cols {row}")
    biggest_cols = sorted(detect_boundaries(np.asarray(row), 0))
    return [
        row.crop((left, 0, right, row.height))
        for (left, right) in biggest_cols
    ], biggest_cols


def get_weekday_boundaries(boundaries, threshold):
    logger.debug(f"get_weekday_boundaries {boundaries}")
    # assume that our rows/column size are bigger than threshold
    return [(start, end) for (start, end) in boundaries if end - start > threshold]


def detect_boundaries(image, axis):
    logger.debug(f"detect_boundaries {axis}")
    # mode = most common grayvalue along axis
    modes = np.apply_along_axis(mode, axis, image)

    # find mode-steps, which correspond to edges
    # Everything between edges is a run
    Run = namedtuple("Run", ["s", "e", "v"])
    runs = []
    start = 0
    for end in range(1, len(modes)):
        # has to be > 1% of 256 grayvalues more different
        if abs(int(modes[end]) - int(modes[start])) > 3:
            runs.append(Run(start, end, int(modes[start])))
            start = end
    runs.append(Run(start, end, int(modes[start])))

    # ignore small rows/cols: 1% of image size
    core = [k for k, r in enumerate(runs) if r.e - r.s > 0.01 * len(modes)]

    boundaries = [0]
    for i, j in zip(core, core[1:]):
        # between are the small assorted runs
        between = runs[i + 1:j]
        if runs[i].v != runs[j].v:
            boundaries.append(runs[j].s)
        elif is_separator_strip(between, runs[i].v):
            boundaries.append(between[0].s)
    boundaries.append(len(modes) - 1)

    # remove white ones
    filtered_bounds = []
    for start, end in zip(boundaries, boundaries[1:]):
        if not is_predominantly_white(image, axis, start, end):
            filtered_bounds.append((start, end))

    # include gap to next boundary
    filtered_bounds = [(b0[0], b1[0]) for b0, b1 in zip(filtered_bounds, filtered_bounds[1:])]
    # re-add the last col to the image border
    filtered_bounds.append((filtered_bounds[-1][1], len(modes) - 1))
    return filtered_bounds


def mode(a):
    u, c = np.unique(a, return_counts=True)
    return u[c.argmax()]


def is_separator_strip(between, background):
    """True if the runs between two same-background core runs form a single
    excursion away from that background (a separator strip), rather than
    repeatedly leaving and returning to it (logos inside a cell)."""
    if not between:
        return False
    not_bg = [k for k, run in enumerate(between) if run.v != background]
    return bool(not_bg) and not_bg[-1] - not_bg[0] + 1 == len(not_bg)


def is_predominantly_white(image, axis, start, end):
    if axis == 0:
        return mode(image[:,start:end]) > 230
    else:
        return mode(image[start:end]) > 230


def price_from_text(text):
    price_re = re.compile(r"€\s*(\d+,\d\d)\s*/\s*€\s*(\d+,\d\d)")
    match = price_re.search(text or "")
    if match is None:
        return None
    return f"€{match.group(1)} / €{match.group(2)}"


def extract_text(pil_image, page, x, y, price_on_lhs, dpi=300):
    logger.debug(f"extract_text")
    f = 72 / dpi
    rect = pymupdf.Rect(x[0] * f, y[0] * f, x[1] * f, y[1] * f)
    text = page.get_text(sort=True, clip=rect)
    price = price_from_text(text)
    if price is None:
        price = get_price(pil_image, x, y, price_on_lhs, dpi=dpi)
    is_vegan = get_veggie_by_symbol(pil_image, x, y, dpi=dpi)
    return filter_text(text), price, is_vegan


def get_price(pil_image, x, y, price_on_lhs, dpi=300):
    logger.debug(f"get_price")
    xNew = [x[0], (x[0] + x[1]) / 2.0] if price_on_lhs else [(x[0] + x[1]) / 2.0, x[1]]
    cell = pil_image.crop((xNew[0], y[1] - 0.2 * dpi, xNew[1], y[1]))
    tessdata_dir = pathlib.Path(__file__).parent.resolve()
    # also test with ignored separatorline at the top
    trimmed = cell.crop((0, cell.height // 6, cell.width, cell.height))
    candidates = []
    for image in (cell, trimmed):
        for lang, oem in (("Netto", None), ("deu", 0)):
            extra = f"--oem {oem} " if oem is not None else ""
            text = pytesseract.image_to_string(
                image,
                lang=lang,
                config=f"--tessdata-dir {tessdata_dir} {extra}--psm 7 -c tessedit_char_whitelist=0123456789,/€",
            )
            logger.debug(f"get_price {lang} oem={oem}: {text!r}")
            candidates.append(text)
            price = price_from_text(text)
            if price is not None:
                return price
    logger.warning(f"get_price: no candidate matched: {candidates!r}")
    return ""


def get_veggie_by_symbol(pil_image, x, y, dpi=300):
    logger.debug(f"get_veggie_by_symbol")
    veg_symbol = Image.open("veggie_symbol.png")
    cell = pil_image.crop((x[0], y[0], x[1], y[1]))
    for scale in np.arange(0.7, 1.3, 0.05):
        veg_symbol_resized = veg_symbol.resize(
            (int(veg_symbol.width * scale), int(veg_symbol.height * scale))
        )
        try:
            result = match_template(np.asarray(cell), np.asarray(veg_symbol_resized))
        except ValueError:
            continue
        if bool(np.max(result) > 0.9):
            return True
    return False


def filter_text(text):
    logger.debug(f"filter_text")
    lines = text.splitlines()
    exclude = r"\d+|Wochentag|Montag|Dienstag|Mittwoch|Donnerstag|Freitag|Samstag|Sonntag|Speiseplan MFC Cafeteria|Speiseplan Bistro|/|Änderungen vorbehalten|MFC Cafeteria|Campus Lübeck|Zusatzgericht|Vegetarisch|Öffnungszeiten"
    filtered_text = [
        line.strip()
        for line in lines
        if line.strip() != ""
        and line.strip() != "-"
        and len(line.strip()) > 1
        and not re.search(exclude, line)
    ]
    return filtered_text
