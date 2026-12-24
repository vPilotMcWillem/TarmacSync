# -*- coding: utf-8 -*-
"""The icons before the headings of the settings window: the Tarmac icons (TarmacXP: features/*.svg) with fewer lines and
without their background, so that they stay clear at the size of a letter.  Drawn with lines: no texture needed."""
from __future__ import annotations

import math

from . import airmap
from .barcanvas import BLUE, GREY, INK, YELLOW, Canvas

GRID = 24.0                                         # every icon is drawn on a square of 24 x 24
Point = tuple[float, float]
Colour = tuple[float, ...]


class Pen:
    """Draws on the 24 x 24 square of one icon."""

    def __init__(self, canvas: Canvas, x: float, y: float, size: float) -> None:
        self.canvas, self.x, self.y, self.k = canvas, x, y, size / GRID

    def _at(self, x: float, y: float) -> Point:
        return self.x + x * self.k, self.y + y * self.k

    def line(self, points: list[Point], colour: Colour = INK, thick: float = 2.0, closed: bool = False) -> None:
        """A line through these points, with round ends and corners."""
        width = max(1.2, thick * self.k)
        path = points + points[:1] if closed else points
        for a, b in zip(path, path[1:]):            # add_line lies half a pixel lower and to the right, as in ImGui
            (x0, y0), (x1, y1) = self._at(*a), self._at(*b)
            self.canvas.add_line(x0 - 0.5, y0 - 0.5, x1 - 0.5, y1 - 0.5, colour, width)
        for point in points:
            self.canvas.add_circle_filled(*self._at(*point), width / 2.0, colour)

    def box(self, x0: float, y0: float, x1: float, y1: float, colour: Colour = INK, thick: float = 2.0, round_: float = 2.0) -> None:
        """The edge of a box with round corners."""
        self.canvas.add_rect(*self._at(x0, y0), *self._at(x1, y1), colour, round_ * self.k, 0, max(1.2, thick * self.k))

    def dot(self, x: float, y: float, r: float, colour: Colour = INK) -> None:
        self.canvas.add_circle_filled(*self._at(x, y), r * self.k, colour)

    def ring(self, x: float, y: float, r: float, colour: Colour = INK, thick: float = 2.0) -> None:
        self.line([(x + r * math.cos(i * math.pi / 8), y + r * math.sin(i * math.pi / 8)) for i in range(16)], colour, thick, True)

    def plane(self, x: float, y: float, r: float, right: bool = False, colour: Colour = INK) -> None:
        """The aircraft of the bars, r = half its length, with its nose up or to the right."""
        k = r / 62.0
        for part in airmap.AIRCRAFT:
            points = [self._at(x - py * k, y + px * k) if right else self._at(x + px * k, y + py * k) for px, py in part]
            for a, b in zip(points[1:], points[2:]):
                self.canvas.add_triangle_filled(*points[0], *a, *b, colour)


def _simbrief(p: Pen) -> None:                      # sync_real_flight_data.svg
    p.line([(18, 11), (18, 6), (14, 2), (4, 2), (4, 22), (11, 22)])
    p.line([(8, 8), (13, 8)], GREY, 1.6)
    p.line([(8, 12.5), (13, 12.5)], GREY, 1.6)
    p.line([(13, 18), (16.5, 21.5), (22.5, 14.5)], BLUE, 2.6)


def _departure(p: Pen) -> None:                     # pilot_stops_before_runway.svg
    p.plane(12, 6.5, 6.5)
    p.line([(2, 16), (22, 16)], YELLOW, 1.8)
    for x in (2.5, 10, 17.5):
        p.line([(x, 21), (x + 4, 21)], YELLOW, 1.8)


def _arrival(p: Pen) -> None:                       # pilot_to_your_stand.svg
    p.box(5, 1.5, 19, 5.5, round_=1.0)
    p.line([(7, 9), (17, 9)], YELLOW, 1.8)
    p.plane(12, 17, 6)


def _bar(p: Pen) -> None:                           # sync_taxi_bar.svg, without the yellow
    p.box(1, 5, 23, 19, round_=4)
    p.line([(5.5, 12), (12, 12)], BLUE, 2.6)
    p.line([(15.5, 12), (18.5, 12)], GREY, 1.8)


def _taxi_bar(p: Pen) -> None:                      # sync_taxi_bar.svg
    p.box(1, 5, 23, 19, round_=4)
    p.line([(5.5, 12), (10, 12)], BLUE, 2.6)
    p.line([(13, 12), (14.5, 12)], YELLOW, 2.0)
    p.line([(17.5, 12), (19, 12)], YELLOW, 2.0)


def _flight_bar(p: Pen) -> None:                    # sync_flight_bar.svg
    p.box(1, 5, 23, 19, round_=4)
    p.line([(4.8, 12), (7.8, 12)], BLUE, 2.6)
    p.plane(15.5, 12, 5.4, right=True)


def _units(p: Pen) -> None:                         # sync_units.svg: a ruler
    p.box(1, 6, 23, 18, round_=1.5)
    for x, y in ((5.5, 11), (10, 13), (14, 11), (18.5, 13)):
        p.line([(x, 7), (x, y)], BLUE if y == 13 else INK, 1.6)


def _map(p: Pen) -> None:                           # pilot_moving_map.svg
    p.line([(2, 6), (8.5, 3), (15.5, 6), (22, 3), (22, 18), (15.5, 21), (8.5, 18), (2, 21)], closed=True)
    p.line([(5.5, 16), (10.5, 13.5), (13.5, 10), (18.5, 8)], BLUE, 2.4)
    p.dot(13.5, 10, 1.9, YELLOW)


def _traffic(p: Pen) -> None:                       # pilot_follows_traffic.svg
    p.plane(8, 7.5, 7)
    p.plane(17, 16.5, 6.5, colour=BLUE)


def _connections(p: Pen) -> None:                   # sync_browser_extension.svg: a piece of a puzzle
    p.line([(3, 8), (7.5, 8), (7, 4.5), (9.5, 2.2), (12, 4.5), (11.5, 8), (16, 8), (16, 12.5), (19.5, 12), (21.8, 14.5),
            (19.5, 17), (16, 16.5), (16, 21.5), (3, 21.5)], closed=True)
    p.line([(6.2, 14.7), (8.7, 17.2), (12.8, 12.3)], BLUE, 2.2)


def _tarmacpilot(p: Pen) -> None:                   # TarmacPilot_icon.svg: the aircraft on its line
    p.line([(2, 22), (4.5, 17.5), (8, 13.5)], YELLOW, 2.0)
    p.plane(12, 11, 7.5)
    p.line([(16.5, 5.5), (22, 2.5)], BLUE, 2.6)


def _camera(p: Pen) -> None:                        # sync_obs.svg: a video camera
    p.box(1, 6, 15.5, 18.5, round_=2.5)
    p.line([(15.5, 11), (22.5, 7), (22.5, 17.5), (15.5, 13.5)])
    p.dot(5.8, 10.3, 2.1, YELLOW)


ICONS = {"simbrief": _simbrief, "departure": _departure, "arrival": _arrival, "bar": _bar, "taxi_bar": _taxi_bar,
         "flight_bar": _flight_bar, "units": _units, "map": _map, "traffic": _traffic, "connections": _connections,
         "tarmacpilot": _tarmacpilot, "camera": _camera}


def draw(canvas: Canvas, name: str, x: float, y: float, size: float) -> None:
    """Draw the icon with its top left corner at x, y."""
    ICONS[name](Pen(canvas, x, y, size))
