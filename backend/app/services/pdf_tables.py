"""Turns the tables in a PDF back into rows and columns, from where each letter stands on the page.

A PDF has no cells, only text at a place. Whoever calls this says which line is a row of headings; everything below it
goes to the heading it stands under. Where that is not certain the pieces are kept apart with a bar, so that two
figures can never run together into one.
"""

import ctypes
import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from app.ai.documents import _pdfium_lock

MAX_PAGES = 40
MAX_CHARS = 400_000
MAX_SECONDS = 20
CELL_GAP = 0.6  # of the letter height: anything wider separates two cells
WORD_GAP = 0.16


class TooLarge(ValueError):
    pass


@dataclass
class Piece:
    """Words that belong together, and where they stand. y grows downwards."""

    text: str
    left: float
    right: float
    top: float
    bottom: float
    sure: bool = True  # False: read off a picture, and it may be wrong

    @property
    def middle(self) -> float:
        return (self.top + self.bottom) / 2


@dataclass
class Page:
    lines: list[list[Piece]] = field(default_factory=list)
    rules: list[tuple[float, float, float]] = field(default_factory=list)  # horizontal: (y, left, right)


@dataclass
class Table:
    """Where the columns of the last headings are, and which of them say where a lane begins and ends."""

    spans: list[tuple[float, float]]
    ends: list[int]


# --- Reading the page -------------------------------------------------------------------------------


def _letters(textpage: Any, raw: Any, height: float) -> list[tuple[str, float, float, float, float]]:
    found = []
    for i in range(textpage.count_chars()):
        char = chr(raw.FPDFText_GetUnicode(textpage, i) or 32)
        if char.isspace() or char in "\x00\x02\ufffe\uffff":
            continue
        left, bottom, right, top = textpage.get_charbox(i, loose=True)
        if right > left:
            found.append((char, left, right, height - top, height - bottom))
    return found


def _lines(letters: list[tuple[str, float, float, float, float]]) -> list[list[Piece]]:
    rows: list[list[tuple[str, float, float, float, float]]] = []
    for letter in sorted(letters, key=lambda x: (x[3] + x[4]) / 2):
        middle, height = (letter[3] + letter[4]) / 2, letter[4] - letter[3]
        for row in reversed(rows[-3:]):
            first = row[0]
            if abs(middle - (first[3] + first[4]) / 2) <= 0.35 * min(height, first[4] - first[3]):
                row.append(letter)
                break
        else:
            rows.append([letter])
    result = []
    for row in rows:
        row.sort(key=lambda x: x[1])
        pieces: list[Piece] = []
        for char, left, right, top, bottom in row:
            size = bottom - top
            gap = left - pieces[-1].right if pieces else None
            if gap is None or gap > CELL_GAP * size:
                pieces.append(Piece(char, left, right, top, bottom))
                continue
            last = pieces[-1]
            if gap < -0.6 * (right - left) and last.text[-1] == char:
                continue  # printed twice, a little apart, to look bold
            last.text += (" " if gap > WORD_GAP * size else "") + char
            last.right, last.top, last.bottom = max(last.right, right), min(last.top, top), max(last.bottom, bottom)
        result.append(pieces)
    return result


def _rules(page: Any, raw: Any, height: float) -> list[tuple[float, float, float]]:
    """Every level line, whether drawn as a line or as the edge of a box."""
    found = []
    x, y = ctypes.c_float(), ctypes.c_float()
    for item in page.get_objects(filter=[raw.FPDF_PAGEOBJ_PATH]):
        count = raw.FPDFPath_CountSegments(item)
        if count > 2000:
            continue
        matrix, before, start = item.get_matrix(), None, None
        for i in range(count):
            segment = raw.FPDFPath_GetPathSegment(item, i)
            raw.FPDFPathSegment_GetPoint(segment, x, y)
            point = matrix.on_point(x.value, y.value)
            if raw.FPDFPathSegment_GetType(segment) == raw.FPDF_SEGMENT_MOVETO:
                start = point
            elif before:
                _level(found, before, point, height)
            if start and raw.FPDFPathSegment_GetClose(segment):
                _level(found, point, start, height)
            before = point
        if len(found) > 20_000:
            break
    return sorted(set(found))


def _level(found: list, a: tuple[float, float], b: tuple[float, float], height: float) -> None:
    if abs(a[1] - b[1]) < 0.5 and abs(a[0] - b[0]) > 8:
        found.append((round(height - a[1], 1), round(min(a[0], b[0]), 1), round(max(a[0], b[0]), 1)))


def read(data: bytes) -> list[Page]:
    """Raises TooLarge, or whatever pdfium raises for a damaged or locked file."""
    import pypdfium2
    import pypdfium2.raw as raw

    started, total, pages = time.monotonic(), 0, []
    with _pdfium_lock:
        pdf = pypdfium2.PdfDocument(data)
        try:
            if len(pdf) > MAX_PAGES:
                raise TooLarge
            for page in pdf:
                height, textpage = page.get_height(), page.get_textpage()
                total += textpage.count_chars()
                if total > MAX_CHARS or time.monotonic() - started > MAX_SECONDS:
                    raise TooLarge
                pages.append(Page(_lines(_letters(textpage, raw, height)), _rules(page, raw, height)))
                textpage.close()
                page.close()
        finally:
            pdf.close()
    return pages


# --- Finding the columns ------------------------------------------------------------------------------


def _merge(lines: Sequence[list[Piece]]) -> list[Piece]:
    """Headings over two or three lines, put together: what stands above each other belongs together."""
    result: list[Piece] = []
    for piece in sorted((p for line in lines for p in line), key=lambda p: (p.left, p.top)):
        over = [r for r in result if min(r.right, piece.right) - max(r.left, piece.left) > 0]
        if not over:
            result.append(Piece(piece.text, piece.left, piece.right, piece.top, piece.bottom, piece.sure))
            continue
        r = over[0]
        r.text = f"{r.text} {piece.text}" if piece.top >= r.top else f"{piece.text} {r.text}"
        r.left, r.right = min(r.left, piece.left), max(r.right, piece.right)
        r.top, r.bottom = min(r.top, piece.top), max(r.bottom, piece.bottom)
    return sorted(result, key=lambda p: p.left)


def _spread(spans: list[tuple[float, float]], lines: list[list[Piece]]) -> list[tuple[float, float]]:
    """A heading is often narrower than what is below it. Widen it with the pieces that touch it and no other."""
    spans = list(spans)
    for line in lines:
        for p in line:
            touched = [i for i, (a, b) in enumerate(spans) if min(b, p.right) - max(a, p.left) > 0]
            if len(touched) == 1:
                i = touched[0]
                low = spans[i - 1][1] if i else 0.0
                high = spans[i + 1][0] if i + 1 < len(spans) else float("inf")
                spans[i] = (max(low, min(spans[i][0], p.left)), min(high, max(spans[i][1], p.right)))
    return spans


def _column(spans: list[tuple[float, float]], left: float, right: float) -> int:
    def fit(i: int) -> tuple[float, float]:
        a, b = spans[i]
        shared = min(b, right) - max(a, left)
        return (max(shared, 0.0), min(shared, 0.0))

    return max(range(len(spans)), key=fit)


def _placed(spans: list[tuple[float, float]], line: list[Piece]) -> dict[int, list[Piece]]:
    cells: dict[int, list[Piece]] = {}
    for p in line:
        touched = [i for i, (a, b) in enumerate(spans) if min(b, p.right) - max(a, p.left) > 0]
        words = p.text.split()
        if len(touched) < 2 or len(words) < 2:
            cells.setdefault(_column(spans, p.left, p.right), []).append(p)
            continue
        # Two cells set so tightly that they look like one. Letters are taken as equally wide, which is close enough
        # to tell which heading a word stands under.
        width, at = (p.right - p.left) / max(1, len(p.text)), 0
        for word in words:
            at = p.text.index(word, at)
            left = p.left + at * width
            piece = Piece(word, left, left + len(word) * width, p.top, p.bottom, p.sure)
            column = _column(spans, piece.left, piece.right)
            if column in cells and cells[column][-1].top == p.top and cells[column][-1].right <= piece.left:
                last = cells[column][-1]
                cells[column][-1] = Piece(f"{last.text} {word}", last.left, piece.right, p.top, p.bottom, p.sure)
            else:
                cells.setdefault(column, []).append(piece)
            at += len(word)
    return cells


def _join(pieces: list[Piece]) -> str:
    """Figures that end up in one cell are kept apart: "1,050 | 1,700" is not a price, and will be reported."""
    texts = [p.text for p in sorted(pieces, key=lambda p: (round(p.top), p.left))]
    figures = sum(bool(re.search(r"\d", t)) for t in texts)
    return (" | " if figures > 1 else " ").join(texts)


def _band(rules: list[tuple[float, float, float]], span: tuple[float, float], y: float) -> tuple[float, float] | None:
    """The box around this height in this column, if lines are drawn above and below it."""
    centre = (span[0] + span[1]) / 2
    levels = [level for level, left, right in rules if left - 1 <= centre <= right + 1]
    above, below = [v for v in levels if v <= y], [v for v in levels if v > y]
    return (max(above), min(below)) if above and below else None


def _rest_of_heading(heads: list[Piece], line: list[Piece]) -> bool:
    """A line right above or below the headings with the other half of some of them: "T/T" over "(days)"."""
    gap = max(line[0].top - heads[0].bottom, heads[0].top - line[0].bottom)
    if gap > 0.5 * (heads[0].bottom - heads[0].top) or len(line) >= len(heads):
        return False
    return all(
        sum(min(h.right, p.right) - max(h.left, p.left) > 0 for h in heads) <= 1
        and not re.fullmatch(r"\D{0,4}[\d.,]+\D{0,4}", p.text)
        for p in line
    )


Heading = Callable[[list[str]], list[int] | None]


class Unsure(str):
    """The text of a cell that was read off a picture and may be wrong."""


def _marked(text: str, pieces: list[Piece]) -> str:
    return text if all(p.sure for p in pieces) else Unsure(text)


def grids(pages: list[Page], heading: Heading) -> list[tuple[str, list[list[str]]]]:
    """One grid per page, a row per line of text. heading() says whether a row names columns, and if so which of
    them may be merged over several rows (none is fine)."""
    table: Table | None = None
    result = []
    for number, page in enumerate(pages, 1):
        lines = page.lines
        heads: dict[int, tuple[int, list[Piece], list[int]]] = {}  # first line -> (how many lines, headings, ends)
        for size in (1, 2, 3):
            if heads:
                break
            at = 0
            while at + size <= len(lines):
                block = lines[at : at + size]
                close = all(
                    b[0].top - a[0].bottom < 0.9 * (a[0].bottom - a[0].top)
                    for a, b in zip(block, block[1:], strict=False)
                )
                pieces = _merge(block) if size > 1 else block[0]
                ends = heading([p.text for p in pieces]) if close and len(pieces) > 1 else None
                if ends is not None:
                    heads[at] = (size, pieces, ends)
                    at += size
                else:
                    at += 1
        for at, (size, pieces, _) in sorted(heads.items()):
            above = at > 0 and at - 1 not in heads and _rest_of_heading(pieces, lines[at - 1])
            below = at + size < len(lines) and _rest_of_heading(pieces, lines[at + size])
            whole = _merge(lines[at - above : at + size + below])
            if (above or below) and (ends := heading([p.text for p in whole])) is not None:
                del heads[at]
                heads[at - above] = (size + above + below, whole, ends)
        grid: list[list[str]] = [[] for _ in lines]
        starts = [*sorted(heads), len(lines)]
        for i in range(starts[0]) if table is None else ():
            grid[i] = [p.text for p in lines[i]]
        if table is None:
            blocks = []
        else:
            blocks = [(0, starts[0], table)]
        for start, stop in zip(starts, starts[1:], strict=False):
            size, pieces, ends = heads[start]
            table = Table([(p.left, p.right) for p in pieces], ends)
            grid[start] = [_marked(p.text, [p]) for p in pieces]
            blocks.append((start + size, stop, table))
        for start, stop, columns in blocks:
            _fill(grid, page, start, stop, columns)
        result.append((f"Page {number}", grid))
    return result


def _fill(grid: list[list[str]], page: Page, start: int, stop: int, table: Table) -> None:
    rows = [i for i in range(start, stop) if len(page.lines[i]) > 1]
    table.spans = _spread(table.spans, [page.lines[i] for i in rows])
    placed = {i: _placed(table.spans, page.lines[i]) for i in range(start, stop)}
    # The text of a merged cell stands in the middle of its box, not on the first row. Only drawn lines tell which
    # rows it is for. Without them such a row stays without a place, and is reported.
    merged: dict[tuple[int, tuple[float, float]], list[Piece]] = {}
    for i in range(start, stop):
        for column in table.ends:
            for p in placed[i].get(column, []):
                if band := _band(page.rules, table.spans[column], p.middle):
                    merged.setdefault((column, band), []).append(p)
    for i in range(start, stop):
        cells, line = placed[i], page.lines[i]
        others = [c for c in cells if c not in table.ends]
        if not others:
            for column in table.ends:
                band = _band(page.rules, table.spans[column], line[0].middle)
                if band and any(
                    band[0] < page.lines[k][0].middle < band[1] and any(c not in table.ends for c in placed[k])
                    for k in range(start, stop)
                    if k != i
                ):
                    break
            else:
                grid[i] = [" ".join(p.text for p in line)] if len(line) == 1 else [p.text for p in line]
            continue
        if len(line) == 1:  # a sentence below the table, not a cell
            grid[i] = [line[0].text]
            continue
        row = [""] * len(table.spans)
        for column, pieces in cells.items():
            row[column] = _marked(_join(pieces), pieces)
        for column in table.ends:
            band = _band(page.rules, table.spans[column], line[0].middle)
            if band and (column, band) in merged:
                pieces = sorted(merged[column, band], key=lambda p: (p.top, p.left))
                row[column] = _marked(" ".join(p.text for p in pieces), pieces)
        grid[i] = row
