"""A list has the same background as the bar it hangs on."""
import inspect

import pytest
from TarmacSync import main as TS
from TarmacSync.TarmacSync_lib import barcanvas, choices


class Panel:
    def __init__(self):
        self.fills = []

    def __getattr__(self, name):
        return lambda *a, **k: (0.0, 0.0) if name in ("calc_text_size", "get_window_position") else None

    def get_window_size(self):
        return 300.0, 200.0

    def get_window_draw_list(self):
        return self

    def get_color_u32_rgba(self, *c):
        return c

    def add_rect_filled(self, *a):
        self.fills.append(a[4])


@pytest.mark.parametrize("opacity", [10, 59, 92, 100])
def test_both_lists_and_the_bar_have_the_same_background(opacity):
    a, b = Panel(), Panel()
    TS.draw_pick(a, {"state": "list", "name": "", "title": "RWY", "options": [], "now": ""}, None, opacity)
    grid = type("G", (), {"names": [], "first": lambda s, n: 0, "__getattr__": lambda s, n: 0})()
    try:
        choices.draw_grid(b, grid, "STAND", "", 0, None, 1.0, 20.0, 8.0, opacity)
    except Exception:                               # the background is drawn first; the rest needs a real grid
        pass
    assert a.fills[0] == b.fills[0] == barcanvas.NAVY[:3] + (opacity / 100.0,)


def test_the_list_takes_the_opacity_of_its_own_bar():
    assert 'pick.get("bar", "bar") + "_opacity"' in inspect.getsource(TS)
