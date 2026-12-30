"""What the pilot can choose in the bars themselves: the runways with the best wind first, and the stands in a grid.

No X-Plane calls: the plugin asks for the rows, draws them on a canvas and says which one the mouse is on."""
import math
import re
import textwrap
from typing import Any, NamedTuple

from . import airmap, aptdata, barcanvas

Row = dict[str, Any]
Box = tuple[float, float, float, float]

CHAR_PX = 7.0                       # one letter at scale 1 (the letters are all as wide)
GRID_LETTERS, GRID_COLUMNS = 84, 10  # a grid of stands is at most this wide
BESIDE_M = 100.0                    # so much further over the aircraft than straight along the runway: still at it
SURE_TAKEOFFS = 2                   # so many real take-offs tell the runway in use
SAME_WIND_KT = 2.0                  # parallel runways have the same wind
GRID_ROWS = 14                      # and this high; the rest comes with the mouse wheel
# a narrow list: (what is left of the words, letters between the columns), the widest first
SHORTER: tuple[tuple[dict[str, str], int], ...] = (
    ({}, 3),
    ({"headwind ": "head ", "tailwind ": "tail ", "crosswind ": "cross ", "crosses ": "x "}, 2),
    ({"headwind ": "H", "tailwind ": "T", "crosswind ": "X", " kt": "", "crosses ": "x "}, 1))


def wind_of(text: str | None) -> tuple[float, float] | None:
    """(from where in true degrees, knots) of "230/15G25"; None without a report, with calm or with variable wind."""
    direction, _, speed = str(text or "").partition("/")
    if not direction.isdigit():
        return None
    return float(direction), float(speed.partition("G")[0])


def far_end(name: str, ends: dict[str, Row]) -> Row | None:
    """The other end of this runway; an airport in the USA calls it 9L, not 09L."""
    number = re.match(r"\d+", name)
    other = airmap.other_end(name) or ("%02d%s" % ((int(number[0]) + 17) % 36 + 1, name[number.end():]) if number else "")
    return ends.get(other) or ends.get(other.lstrip("0"))


def on_runway(airport: Row, lat: float, lon: float) -> bool:
    """On or right beside one of the runways of this airport."""
    ends = {str(r["name"]): r for r in airport.get("runways") or ()}
    for name, here in ends.items():
        there = far_end(name, ends)
        if there:
            both = aptdata.distance_m(lat, lon, here["lat"], here["lon"]) + aptdata.distance_m(lat, lon, there["lat"], there["lon"])
            if both - aptdata.distance_m(here["lat"], here["lon"], there["lat"], there["lon"]) < BESIDE_M:
                return True
    return False


def heading(name: str, ends: dict[str, Row]) -> float | None:
    """The true heading of a runway, from its two ends; without the other end from its number."""
    here, there = ends.get(name), far_end(name, ends)
    if here and there:
        north = there["lat"] - here["lat"]
        east = (there["lon"] - here["lon"]) * math.cos(math.radians(here["lat"]))
        if north or east:
            return math.degrees(math.atan2(east, north)) % 360.0
    number = re.match(r"\d+", name)
    return float(number[0]) * 10.0 if number else None


def runway_rows(airport: Row, wind: str | None) -> list[Row]:
    """All runways; with a wind report the most headwind first and the wind along and across each of them."""
    ends = {str(r["name"]): r for r in airport.get("runways") or ()}
    blows = wind_of(wind)
    rows: list[tuple[int, Row]] = []
    for name in ends:
        axis = heading(name, ends)
        if blows is None or axis is None:
            rows.append((0, {"name": name}))
            continue
        angle = math.radians(blows[0] - axis)
        along, across = round(blows[1] * math.cos(angle)), abs(round(blows[1] * math.sin(angle)))
        rows.append((along, {"name": name, "middle": "%s %d kt" % ("tailwind" if along < 0 else "headwind", abs(along)),
                             "end": "crosswind %d kt" % across if across else ""}))
    return [row for _along, row in sorted(rows, key=lambda r: -r[0])]       # the same wind: the order of the airport


def runway_in_use(airport: Row, wind: str | None, takeoffs: dict[str, int], online: list[str],
                  here: tuple[float, float]) -> tuple[str, int] | None:
    """(departure runway of now, how sure: 3 = real take-offs, 2 = the runways of VATSIM or IVAO, 1 = the wind report), only
    from real data; None when nothing is known.  Of runways that are equally good the nearest of the long ones."""
    ends = {str(r["name"]): r for r in airport.get("runways") or ()}
    seen = {name: count for name, count in takeoffs.items() if name in ends and count >= SURE_TAKEOFFS}
    if seen:
        return max(seen, key=lambda name: seen[name]), 3
    named = [name for name in online if name in ends]
    if not named and not wind:
        return None
    blows, along = wind_of(wind), {}
    for name in named or ends:
        axis = heading(name, ends)
        along[name] = 0.0 if blows is None or axis is None else blows[1] * math.cos(math.radians(blows[0] - axis))
    size = {}
    for name in along:
        other = far_end(name, ends)
        size[name] = aptdata.distance_m(ends[name]["lat"], ends[name]["lon"], other["lat"], other["lon"]) if other else 0.0
    best = max(along.values())
    good = [name for name in along if along[name] >= max(best - SAME_WIND_KT, min(best, 0.0))]     # never tailwind when it can be headwind
    long = [name for name in good if size[name] >= 0.8 * max(size[n] for n in good)]
    return min(long, key=lambda n: aptdata.distance_m(here[0], here[1], ends[n]["lat"], ends[n]["lon"])), 2 if named else 1


def runway_title(icao: str, wind: str | None) -> str:
    """The line above the runways: with which wind they are sorted."""
    return "RWY %s - %s:" % (icao, "wind " + wind.lower() if wind == "CALM" else "wind " + wind if wind else "no wind report")


def margin(pad: float) -> float:
    """What a list is wider than the words in it."""
    return 2 * pad + 10


def title_lines(title: str, width: float, scale: float) -> list[str]:
    """The title of a list, over more lines when it is wider than width."""
    letter = CHAR_PX * scale
    return [title] if len(title) * letter <= width + 1e-6 else textwrap.wrap(title, max(1, int(width / letter + 1e-6)))


def longest_word(text: str) -> int:
    return max((len(word) for word in text.split()), default=1)


class Layout(NamedTuple):
    """The words of a list of rows and where its columns stand."""

    scale: float
    head: list[str]                     # the title or the message, a line each
    rows: list[tuple[str, str, str]]    # as written: in a narrow list shorter
    x2: float                           # the second and third column, from where the words begin
    x3: float
    width: int                          # of the whole list


def row_layout(head: str, rows: list[tuple[str, str, str]], room: float, scale: float, pad: float) -> Layout:
    """A list of rows in at most room pixels: first with shorter words, then with smaller letters."""
    avail = room - margin(pad)
    for words, gap in SHORTER:
        short = [(row[0], *(_shorten(text, words) for text in row[1:])) for row in rows]
        first, second, third = (max((len(row[i]) for row in short), default=0) for i in range(3))
        x2 = first + gap
        x3 = x2 + second + gap
        table = x3 + third if third else x2 + second if second else first
        if table * CHAR_PX * scale <= avail:
            break
    scale = min(scale, avail / (CHAR_PX * max(table, longest_word(head))))
    lines = title_lines(head, avail, scale) if head else []      # no title: only the rows
    wide = max([table] + [len(line) for line in lines]) * CHAR_PX * scale
    return Layout(scale, lines, short, x2 * CHAR_PX * scale, x3 * CHAR_PX * scale, int(min(room, math.ceil(wide + margin(pad)))))


def _shorten(text: str, words: dict[str, str]) -> str:
    for long, short in words.items():
        text = text.replace(long, short)
    return text


class Grid(NamedTuple):
    """The stands in rows and columns, and which part of them shows."""

    names: tuple[str, ...]
    labels: tuple[str, ...]
    columns: int
    rows: int                       # that show
    all_rows: int
    cell: float                     # the width of one, in pixels
    scale: float                    # of its letters
    room: int                       # so many rows may show
    head: int = 1                   # the lines of its title

    def first(self, scroll: int) -> int:
        """The first row that shows, never past the end."""
        return max(0, min(scroll, self.all_rows - self.rows))

    def size(self, row: float, pad: float) -> tuple[int, int]:
        """Width and height of the list, with one row for its title."""
        return round(self.columns * self.cell + 2 * pad + 8), int(row * (self.head + self.rows) + 2 * pad)


def stand_labels(names: list[str]) -> list[str]:
    """Only the numbers, as on the map; the whole name where two stands would look the same."""
    short = [airmap.stand_number(n) for n in names]
    return [s if short.count(s) == 1 and any(ch.isdigit() for ch in s) else n[:14] for s, n in zip(short, names)]


def grid(airport: Row, scale: float, room: int = GRID_ROWS) -> Grid:
    """All stands of the airport, for a list with letters of this scale and at most room rows."""
    names = [str(s["name"]) for s in airport.get("stands") or ()]
    labels = stand_labels(names)
    letters = max((len(x) for x in labels), default=1) + 2
    columns = max(1, min(GRID_COLUMNS, GRID_LETTERS // letters, len(names) or 1))
    all_rows = -(-len(names) // columns)
    return Grid(tuple(names), tuple(labels), columns, max(1, min(room, GRID_ROWS, all_rows)), all_rows, letters * CHAR_PX * scale,
                scale, room)


def fit(g: Grid, title: str, width: int, pad: float) -> Grid:
    """The same stands in a list of at most width pixels: fewer columns, and only when one does not fit smaller letters.
    It is never narrower than its title; a title that is wider than width goes over more lines."""
    letters = max((len(x) for x in g.labels), default=1) + 2
    cells = width - 2 * pad - 8
    scale = min(g.scale, cells / (letters * CHAR_PX), (width - margin(pad)) / (longest_word(title) * CHAR_PX))
    columns = max(1, min(g.columns, int(cells / (letters * CHAR_PX * scale) + 1e-6)))
    wide = max(columns * letters * CHAR_PX * scale + 2 * pad + 8, len(title) * CHAR_PX * scale + margin(pad))
    wide = min(width, math.ceil(wide - 1e-6))
    all_rows = -(-len(g.names) // columns)
    return g._replace(columns=columns, rows=max(1, min(g.room, GRID_ROWS, all_rows)), all_rows=all_rows,
                      cell=(wide - 2 * pad - 8) / columns, scale=scale, head=len(title_lines(title, wide - margin(pad), scale)))


def cell_at(g: Grid, scroll: int, x: float, y: float, row: float, pad: float) -> int | None:
    """The number of the stand at x, y from the top left corner of the list, or None."""
    column, line = math.floor((x - pad) / g.cell), math.floor((y - pad) / row) - g.head
    if not (0 <= column < g.columns and 0 <= line < g.rows):
        return None
    number = (g.first(scroll) + line) * g.columns + column
    return number if number < len(g.names) else None


def draw_grid(canvas: Any, g: Grid, title: str, now: str, scroll: int, over: int | None, scale: float, row: float, pad: float,
              opacity: float = 92) -> None:
    """The stands: the one of now yellow, the one under the mouse lit up, and at the right how far the list is scrolled."""
    w, h = canvas.get_window_size()
    canvas.add_rect_filled(0, 0, w, h, barcanvas.NAVY[:3] + (max(0.0, min(1.0, opacity / 100.0)),), 8.0)
    canvas.add_rect(0, 0, w, h, barcanvas.BLUE, 8.0, 0, 1.5)
    canvas.set_window_font_scale(scale)

    def text(x: float, y: float, words: str, colour: tuple[float, ...]) -> None:
        canvas.set_cursor_screen_pos((x, y))
        canvas.text_colored(words, *colour)

    for line, words in enumerate(title_lines(title, w - margin(pad), scale)):
        text(pad + 4, pad + 4 + row * line, words, barcanvas.GREY)
    first = g.first(scroll)
    for number in range(first * g.columns, min(len(g.names), (first + g.rows) * g.columns)):
        x = pad + (number % g.columns) * g.cell
        y = pad + row * (number // g.columns - first + g.head)
        if number == over:
            canvas.add_rect_filled(x, y, x + g.cell, y + row, barcanvas.SLATE, 5.0)
        text(x + CHAR_PX * scale, y + 4, g.labels[number], barcanvas.YELLOW if g.names[number] == now else barcanvas.INK)
    if g.all_rows > g.rows:
        top, high = pad + row * g.head, row * g.rows
        canvas.add_rect_filled(w - 8, top + high * first / g.all_rows, w - 4, top + high * (first + g.rows) / g.all_rows, barcanvas.SLATE, 2.0)
    canvas.set_window_font_scale(1.0)
