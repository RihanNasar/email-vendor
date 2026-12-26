"""Reads the text off a scanned page or a photo, with where each word stands, so the table can be rebuilt like any other.

Tesseract does the reading, on this server: nothing leaves it. It does make mistakes, and a 3 for an 8 in a price is an
expensive one. So every page is read three times in different ways, and a word counts as sure only when two readings agree.
What is not sure is still used, but marked, for a person to compare with the page.
"""

import csv
import io
import os
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from typing import Any

from app.ai.documents import MAX_PIXELS, _pdfium_lock
from app.services.pdf_tables import Page, Piece, TooLarge

MAX_PAGES = 12
DPI = 300
MAX_SIDE = 4200
SECONDS = 40  # for one reading of one page
CLOSER = 60  # spots per page to look at again
SURE = 60  # tesseract's own figure, 0 to 100


class NoReader(RuntimeError):
    """Tesseract is not installed on this server."""


@lru_cache
def _program() -> str:
    found = shutil.which("tesseract")
    if not found:
        raise NoReader("tesseract")
    return found


def available() -> bool:
    try:
        return bool(_program())
    except NoReader:
        return False


# --- The page as a picture ----------------------------------------------------------------------------


def _from_pdf(data: bytes) -> list[Any]:
    import pypdfium2

    result = []
    with _pdfium_lock:
        pdf = pypdfium2.PdfDocument(data)
        try:
            if len(pdf) > MAX_PAGES:
                raise TooLarge
            for page in pdf:
                scale = min(DPI / 72, MAX_SIDE / max(*page.get_size(), 1))
                result.append(page.render(scale=scale).to_pil().convert("L"))
                page.close()
        finally:
            pdf.close()
    return result


def _from_picture(data: bytes) -> list[Any]:
    from PIL import Image, ImageOps

    with Image.open(io.BytesIO(data)) as image:
        if image.width * image.height > MAX_PIXELS:
            raise TooLarge
        image = ImageOps.exif_transpose(image).convert("L")
    # Small letters are what it gets wrong most.
    grow = min(max(1.0, 2400 / max(image.size)), MAX_SIDE / max(image.size))
    return [image.resize((round(image.width * grow), round(image.height * grow)), Image.Resampling.LANCZOS)]


def _straighten(image: Any) -> Any:
    """Turns a page that lies on its side, then takes out the few degrees it was fed in crooked."""
    import numpy as np
    from PIL import Image

    try:
        said = _run(image, "--psm", "0", kind="osd", seconds=15)
        turn, sure = re.search(r"Rotate: (\d+)", said), re.search(r"Orientation confidence: ([\d.]+)", said)
        if turn and sure and int(turn[1]) and float(sure[1]) > 2:
            image = image.rotate(-int(turn[1]), expand=True, fillcolor=255)
    except (subprocess.SubprocessError, OSError):
        pass  # too little text to tell
    small = image.resize((max(1, image.width * 900 // max(image.size)), max(1, image.height * 900 // max(image.size))))

    def sharp(angle: float) -> float:
        # Level lines of text give the strongest change from one row of the picture to the next.
        rows = (255 - np.asarray(small.rotate(angle, Image.Resampling.BILINEAR, fillcolor=255), dtype=float)).sum(1)
        return float(((rows[1:] - rows[:-1]) ** 2).sum())

    rough = max((a / 2 for a in range(-10, 11)), key=sharp)
    best = max((rough + a / 10 for a in range(-4, 5)), key=sharp)
    if abs(best) < 0.15:
        return image
    return image.rotate(best, Image.Resampling.BICUBIC, fillcolor=255)


def _without_lines(image: Any) -> tuple[Any, list[tuple[float, float, float]]]:
    """(the page without the lines of the table, which disturb the reading; where the level ones were)."""
    import numpy as np
    from PIL import Image

    grey = np.asarray(image).copy()
    dark = grey < min(170, int(grey.mean() * 0.75))

    def long(mask: Any, length: int) -> Any:
        """Dark all along for at least this length, row by row."""
        total = np.pad(mask.cumsum(1), ((0, 0), (1, 0)))
        full = total[:, length:] - total[:, :-length] >= 0.97 * length
        # Every pixel of every such stretch.
        ends = np.zeros((mask.shape[0], mask.shape[1] + 1), dtype=np.int32)
        ends[:, : full.shape[1]] += full
        ends[:, length : length + full.shape[1]] -= full
        return ends.cumsum(1)[:, :-1] > 0

    across = long(dark, max(60, image.width // 22))
    down = long(dark.T, max(60, image.height // 30)).T
    # A black heading bar is not a line.
    level = [y for y in np.flatnonzero(across.any(1))]
    rules, start = [], None
    for y, following in zip(level, [*level[1:], -9], strict=False):
        start = y if start is None else start
        if following == y + 1:
            continue
        if y - start < 14:
            where = np.flatnonzero(across[start : y + 1].any(0))
            for part in np.split(where, np.flatnonzero(np.diff(where) > 30) + 1):
                rules.append(((start + y) / 2, float(part[0]), float(part[-1])))
            low, high = max(0, start - 1), y + 2
            grey[low:high][:, across[start : y + 1].any(0)] = 255
        start = None
    upright = np.flatnonzero(down.any(0))
    for part in np.split(upright, np.flatnonzero(np.diff(upright) > 1) + 1) if len(upright) else ():
        if len(part) < 14:
            left, right = max(0, part[0] - 1), part[-1] + 2
            grey[:, left:right][down[:, part[0] : part[-1] + 1].any(1)] = 255
    return Image.fromarray(grey), rules


# --- Reading ---------------------------------------------------------------------------------------------


def _run(image: Any, *options: str, kind: str = "tsv", seconds: int = SECONDS) -> str:
    out = io.BytesIO()
    image.save(out, "PNG", compress_level=1)
    done = subprocess.run(
        [_program(), "stdin", "stdout", "--dpi", str(DPI), *options, *(["tsv"] if kind == "tsv" else [])],
        input=out.getvalue(),
        capture_output=True,
        timeout=seconds,
        check=True,
        env={**os.environ, "OMP_THREAD_LIMIT": "1"},
    )
    return done.stdout.decode("utf-8", "replace")


def _words(tsv: str, grow: float = 1.0) -> list[dict[str, Any]]:
    result = []
    for row in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        text = (row.get("text") or "").strip().strip("|_[]")
        if row["level"] != "5" or not re.search(r"[\w$€£]", text):
            continue
        left, top = int(row["left"]) / grow, int(row["top"]) / grow
        right, bottom = left + int(row["width"]) / grow, top + int(row["height"]) / grow
        result.append({"text": text, "box": (left, top, right, bottom), "sure": float(row["conf"]) >= SURE})
    return result


def _shared(a: tuple, b: tuple) -> float:
    wide, high = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    small = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return wide * high / small if wide > 0 and high > 0 and small > 0 else 0.0


def _agreed(first: list[dict], *others: list[dict]) -> list[dict]:
    """The first reading, corrected where the others agree with each other and not with it. A word is sure when two saw
    the same characters in the same place."""
    result = []
    for word in first:
        seen = []
        for reading in others:
            there = sorted((w for w in reading if _shared(word["box"], w["box"]) > 0.5), key=lambda w: w["box"][0])
            seen.append(("".join(w["text"] for w in there), bool(there) and all(w["sure"] for w in there)))
        texts = [text for text, _ in seen]
        if word["text"] in texts:
            sure = word["sure"] or any(ok for text, ok in seen if text == word["text"])
            result.append({**word, "sure": sure, "seen": {word["text"], *texts}})
            continue
        twice = next((text for text, ok in seen if text and ok and texts.count(text) > 1), None)
        result.append({**word, "text": twice or word["text"], "sure": bool(twice), "seen": {word["text"], *texts}})
    # What only another one saw is there too, or a price would go missing without a word.
    for reading in others:
        result += [
            {**w, "sure": False, "seen": {w["text"]}}
            for w in reading
            if all(_shared(w["box"], x["box"]) < 0.2 for x in result)
        ]
    return result


def _apart(image: Any, words: list[dict]) -> list[dict]:
    """Dust can make one word out of two cells. Where the ink inside a doubtful word has a wide gap, it is split."""
    import numpy as np

    if not words:
        return []
    heights = sorted(w["box"][3] - w["box"][1] for w in words)
    letter = max(8, int(heights[len(heights) // 2]))
    grey, result = np.asarray(image), []
    for word in words:
        left, top, right, bottom = (max(0, round(v)) for v in word["box"])
        if word["sure"] or right - left < 2 * letter:
            result.append(word)
            continue
        # A letter is more than a few dark dots above each other.
        ink = np.flatnonzero((grey[top:bottom, left:right] < 130).sum(0) >= max(2, letter // 8))
        parts = np.split(ink, np.flatnonzero(np.diff(ink) > 0.8 * letter) + 1) if len(ink) else []
        parts = [p for p in parts if p[-1] - p[0] >= letter // 4]
        if len(parts) < 2:
            result.append(word)
            continue
        for p in parts:
            box = (float(left + p[0]), float(top), float(left + p[-1]), float(bottom))
            result.append({"text": "?", "box": box, "sure": False, "seen": set()})
    return result


def _closer(image: Any, words: list[dict]) -> list[dict]:
    """A third look, at one word at a time and enlarged, where no two readings agreed."""
    from PIL import Image

    result = []
    looked = 0
    for word in words:
        if word["sure"] or looked >= CLOSER:
            result.append(word)
            continue
        looked += 1
        left, top, right, bottom = (round(v) for v in word["box"])
        edge = max(8, (bottom - top) // 3)
        crop = image.crop((max(0, left - edge), max(0, top - edge), right + edge, bottom + edge))
        crop = crop.resize((crop.width * 2, crop.height * 2), Image.Resampling.LANCZOS)
        page = Image.new("L", (crop.width + 80, crop.height + 80), 255)
        page.paste(crop, (40, 40))
        try:
            seen = _words(_run(page, "--psm", "7", seconds=10))
        except (subprocess.SubprocessError, OSError):
            seen = []
        text = " ".join(w["text"] for w in seen)
        if not text:
            result.append(word)
        elif text in word["seen"] and all(w["sure"] for w in seen):
            result.append({**word, "text": text, "sure": True})  # two out of three
        else:
            # A figure is likelier than letters where one of the readings saw a figure.
            result.append(
                {**word, "text": text if re.search(r"\d", text) or not re.search(r"\d", word["text"]) else word["text"]}
            )
    return result


def _once(words: list[dict]) -> list[dict]:
    """The same ink read as two words is one word: the sure one, or else the longer one."""
    kept: list[dict] = []
    for word in sorted(words, key=lambda w: (not w["sure"], -(w["box"][2] - w["box"][0]))):
        if all(_shared(word["box"], k["box"]) < 0.3 for k in kept):
            kept.append(word)
    return kept


def _missed(image: Any, words: list[dict]) -> list[dict]:
    """Ink that no reading turned into a word. It is written down as "?", so that a price never goes missing in silence."""
    import numpy as np

    if not words:
        return []
    dark = np.asarray(image) < 130
    heights = sorted(w["box"][3] - w["box"][1] for w in words)
    letter = max(8, int(heights[len(heights) // 2]))
    for w in words:
        left, top, right, bottom = (int(v) for v in w["box"])
        dark[max(0, top - letter // 2) : bottom + letter // 2, max(0, left - letter // 2) : right + letter // 2] = False
    found = []
    for middle in sorted({round((w["box"][1] + w["box"][3]) / 2) for w in words}):
        if found and middle - (found[-1]["box"][1] + found[-1]["box"][3]) / 2 < letter / 2:
            continue
        top, bottom = max(0, middle - letter // 2), middle + letter // 2
        columns = np.flatnonzero(dark[top:bottom].sum(0) >= 2)
        for part in np.split(columns, np.flatnonzero(np.diff(columns) > letter) + 1) if len(columns) else ():
            tall = np.flatnonzero(dark[top:bottom, part[0] : part[-1] + 1].any(1))
            if part[-1] - part[0] >= letter and len(tall) >= 0.6 * letter:
                box = (float(part[0]), float(top), float(part[-1]), float(bottom))
                found.append({"text": "?", "box": box, "sure": False, "seen": set()})
    return found


def _lines(words: list[dict], scale: float) -> list[list[Piece]]:
    if not words:
        return []
    heights = sorted(w["box"][3] - w["box"][1] for w in words)
    letter = heights[len(heights) // 2] * 1.35  # ink to letter height
    rows: list[list[dict]] = []
    for word in sorted(words, key=lambda w: w["box"][1] + w["box"][3]):
        middle = (word["box"][1] + word["box"][3]) / 2
        if rows and abs(middle - sum(x["box"][1] + x["box"][3] for x in rows[-1]) / 2 / len(rows[-1])) < 0.35 * letter:
            rows[-1].append(word)
        else:
            rows.append([word])
    result = []
    for row in rows:
        pieces: list[Piece] = []
        middle = sum(w["box"][1] + w["box"][3] for w in row) / 2 / len(row)
        top, bottom = (middle - letter / 2) * scale, (middle + letter / 2) * scale
        for word in sorted(row, key=lambda w: w["box"][0]):
            left, right = word["box"][0] * scale, word["box"][2] * scale
            if pieces and left - pieces[-1].right <= 0.62 * letter * scale:
                last = pieces[-1]
                last.text, last.right, last.sure = f"{last.text} {word['text']}", right, last.sure and word["sure"]
            else:
                pieces.append(Piece(word["text"], left, right, top, bottom, word["sure"]))
        result.append(pieces)
    return result


def _page(image: Any) -> Page:
    from PIL import Image, ImageFilter

    image, rules = _without_lines(_straighten(image))
    # The dust of a bad scan breaks letters up, and cleaning a good one takes the corners off them. So both are read.
    cleaned = image.filter(ImageFilter.MedianFilter(5))
    grow = 0.7 if max(image.size) > 3000 else 1.35
    other = image.resize((round(image.width * grow), round(image.height * grow)), Image.Resampling.LANCZOS)
    readings = [
        _words(_run(image, "--psm", "11")),
        _words(_run(cleaned, "--psm", "11")),
        _words(_run(other, "--psm", "6"), grow),
    ]
    words = _closer(cleaned, _apart(cleaned, _agreed(*readings)))
    scale = 72 / DPI
    words = _once(words)
    words += _missed(cleaned, words)
    return Page(_lines(words, scale), sorted((y * scale, a * scale, b * scale) for y, a, b in rules))


def read(data: bytes, *, picture: bool) -> list[Page]:
    """Raises NoReader, TooLarge, or subprocess.TimeoutExpired."""
    _program()
    images = _from_picture(data) if picture else _from_pdf(data)
    with ThreadPoolExecutor(min(3, os.cpu_count() or 1)) as pool:
        return list(pool.map(_page, images))
