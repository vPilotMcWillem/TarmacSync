# -*- coding: utf-8 -*-
"""Letters made of lines, in any size: X-Plane's own letters have one fixed size, those on the map grow along.

A letter is a row of strokes on a grid 4 wide and 6 high; pure Python, no X-Plane calls."""
_GLYPHS = {
    "A": "00 04 26 44 40|02 42", "B": "00 06 36 45 44 33 42 41 30 00|03 33", "C": "45 36 16 05 01 10 30 41",
    "D": "00 06 26 44 42 20 00", "E": "46 06 00 40|03 33", "F": "46 06 00|03 33", "G": "45 36 16 05 01 10 30 41 43 23",
    "H": "00 06|40 46|03 43", "I": "20 26|10 30|16 36", "J": "36 31 20 10 01", "K": "00 06|46 02|13 40", "L": "06 00 40",
    "M": "00 06 23 46 40", "N": "00 06 40 46", "O": "01 05 16 36 45 41 30 10 01", "P": "00 06 36 45 44 33 03",
    "Q": "01 05 16 36 45 41 30 10 01|22 40", "R": "00 06 36 45 44 33 03|23 40", "S": "45 36 16 05 04 13 33 42 41 30 10 01",
    "T": "06 46|26 20", "U": "06 01 10 30 41 46", "V": "06 20 46", "W": "06 10 23 30 46", "X": "00 46|06 40", "Y": "06 23 46|23 20",
    "Z": "06 46 00 40",
    "0": "01 05 16 36 45 41 30 10 01", "1": "05 26 20|10 30", "2": "05 16 36 45 44 00 40", "3": "05 16 36 45 44 33 42 41 30 10 01|13 33",
    "4": "30 36 02 42", "5": "46 06 03 33 42 41 30 10 01", "6": "36 16 05 01 10 30 41 42 33 03", "7": "06 46 10",
    "8": "13 04 05 16 36 45 44 33 13 02 01 10 30 41 42 33", "9": "10 30 41 45 36 16 05 04 13 43",
    "-": "03 43", "+": "03 43|25 21", "/": "00 46", ".": "20 21", "[": "36 16 10 30", "]": "16 36 30 10", "m": "00 03|02 13 22 20|22 33 42 40",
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
