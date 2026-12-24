# -*- coding: utf-8 -*-
"""Letters made of lines, in any size: X-Plane's own letters have one fixed size, those on the map grow along.

A letter is a row of strokes on a grid 4 wide and 6 high; pure Python, no X-Plane calls."""
import unicodedata

_GLYPHS = {
    "A": "00 04 26 44 40|02 42", "B": "00 06 36 45 44 33 42 41 30 00|03 33", "C": "45 36 16 05 01 10 30 41",
    "D": "00 06 26 44 42 20 00", "E": "46 06 00 40|03 33", "F": "46 06 00|03 33", "G": "46 16 05 01 10 40 43 23",
    "H": "00 06|40 46|03 43", "I": "20 26|10 30|16 36", "J": "36 31 20 10 01", "K": "00 06|46 02|13 40", "L": "06 00 40",
    "M": "00 06 23 46 40", "N": "00 06 40 46", "O": "01 05 16 36 45 41 30 10 01", "P": "00 06 36 45 44 33 03",
    "Q": "02 05 16 36 45 42 31 11 02|22 40", "R": "00 06 36 45 44 33 03|23 40", "S": "45 36 16 05 04 13 33 42 41 30 10 01",
    "T": "06 46|26 20", "U": "06 01 10 30 41 46", "V": "06 20 46", "W": "06 10 23 30 46", "X": "00 46|06 40", "Y": "06 23 46|23 20",
    "Z": "06 46 00 40",
    "0": "01 05 16 36 45 41 30 10 01|11 35", "1": "05 26 20|10 30", "2": "05 16 36 45 44 00 40", "3": "05 16 36 45 44 33 42 41 30 10 01|13 33",
    "4": "30 36 02 42", "5": "46 06 03 33 42 41 30 10 01", "6": "36 16 05 01 10 30 41 42 33 03", "7": "06 46 10",
    "8": "13 04 05 16 36 45 44 33 13 02 01 10 30 41 42 33", "9": "10 30 41 45 36 16 05 04 13 43",
    "-": "03 43", ">": "05 43 01", "n": "00 03|02 13 22 20", "+": "03 43|25 21", "/": "00 46", ".": "20 21", "[": "36 16 10 30", "]": "16 36 30 10", "m": "00 03|02 13 22 20|22 33 42 40",
}
STROKES = {}
for _ch, _rows in _GLYPHS.items():
    _out = []
    for _row in _rows.split("|"):
        _p = [(int(q[0]) / 6.0, int(q[1]) / 6.0) for q in _row.split()]
        _out += [q for pair in zip(_p, _p[1:]) for q in pair]
    STROKES[_ch] = tuple(_out)
STEP = 1.0                                          # from one letter to the next, in heights of a capital


def width(text, height):
    """Width of a text whose capitals are this high."""
    return max(0.0, (len(text) * STEP - 1.0 / 3.0) * height)


def lines(text, x, y, height):
    """Ends of lines (two by two) of a text that starts at x on the base line y."""
    out = []
    for ch in text:
        s = STROKES.get(ch) or STROKES.get(ch.upper(), ())
        out += [(x + a * height, y + b * height) for a, b in s]
        x += STEP * height
    return out


# -- small letters, for the bars (the map keeps writing capitals): as above, but y is counted from 2 below the base line
_SMALL = {
    "a": "16 36 45 42|44 14 03 13 32 42", "b": "02 08|05 16 36 45 43 32 12 03", "c": "45 36 16 05 03 12 32 43",
    "d": "42 48|45 36 16 05 03 12 32 43", "e": "04 44 45 36 16 05 03 12 32 43", "f": "12 17 28 38 47|05 35",
    "g": "46 41 30 10 01|45 36 16 05 04 13 33 44", "h": "02 08|05 16 36 45 42", "i": "26 22|28 28", "j": "36 31 20 10 01|38 38",
    "k": "02 08|46 04|15 42", "l": "18 28 23 32 42", "m": "02 06|05 16 25 22|25 36 45 42", "n": "02 06|05 16 36 45 42",
    "o": "03 05 16 36 45 43 32 12 03", "p": "00 06|05 16 36 45 43 32 12 03", "q": "40 46|45 36 16 05 03 12 32 43",
    "r": "02 06|04 26 36 45", "s": "46 06 04 44 42 02", "t": "18 13 22 32 43|06 36", "u": "06 03 12 32 43|46 42",
    "v": "06 22 46", "w": "06 12 24 32 46", "x": "06 42|02 46", "y": "06 23|46 23 10 00", "z": "06 46 02 42",
}


# signs only the bars write (the map draws nothing for them)
_SIGNS = {
    ":": "21 21|24 24", ";": "21 21 10|24 24", ",": "21 10", ".": "20 20", "(": "36 24 22 30", ")": "16 24 22 10", "!": "22 26|20 20",
    "?": "05 16 36 45 44 23 22|20 20", "'": "26 24", '"': "16 14|36 34", "#": "10 16|30 36|02 42|04 44", "$": "45 36 16 05 04 13 33 42 41 30 10 01|27 2" "0",
    "%": "00 46|05 06 16 15 05|30 31 41 40 30", "&": "40 04 05 16 26 35 34 01 10 20 42", "*": "22 24|03 43|12 34|14 32",
    "<": "45 03 41", "=": "02 42|04 44", "@": "32 34 14 12 42 45 36 16 05 01 10 40", "\\": "06 40", "^": "04 26 44", "_": "00 40",
    "`": "16 24", "{": "36 26 25 13 21 20 30", "}": "16 26 25 33 21 20 10", "|": "20 26", "~": "03 14 32 43", "\u00b0": "15 16 26 36 35 25 15",
}


def _pairs(rows, low):
    out = []
    for row in rows.split("|"):
        p = [(int(q[0]) / 6.0, (int(q[1]) - low) / 6.0) for q in row.split()]
        out += zip(p, p[1:])
    return tuple(out)


_FULL = {ch: _pairs(rows, 0) for ch, rows in _GLYPHS.items() if ch not in _SMALL}
_FULL.update({ch: _pairs(rows, 0) for ch, rows in _SIGNS.items()})
_FULL.update({ch: _pairs(rows, 2) for ch, rows in _SMALL.items()})


def strokes(ch):
    """The strokes of one character as ((a, b), (a, b)) in heights of a capital, small letters and all signs included.
    An accented letter is written without its accent; what has no shape at all shows as a question mark."""
    found = _FULL.get(ch)
    if found is None:
        if ch.isspace():
            return ()
        plain = unicodedata.normalize("NFD", ch)[0]
        found = _FULL.get(plain) or _FULL["?"]
    return found


# very small letters (the bars made tiny): a stroke through the 0 would read as an 8, so it stays open, and the G is
# straight, which keeps its shape on so few pixels
SMALL_SHAPES = {"0": _pairs("01 05 16 36 45 41 30 10 01", 0), "G": _pairs("46 06 00 40 43 23", 0)}
