# -*- coding: utf-8 -*-
"""The controls of a window drawn in OpenGL (barcanvas): text, headers, checkboxes, buttons, text fields, drop-down
lists, sliders and scrolling, in the colours and letters of the bars.

Ui answers the calls of Dear ImGui that settings_ui.py makes, with ImGui's sizes and places.  The window runs it only
when something happened or a shown value changed; every frame only the kept arrays are drawn."""
import ctypes
import subprocess
import sys
import time
from types import SimpleNamespace

from . import airmap, barcanvas as bc, gldirect, icons

PAD, GAP_X, GAP_Y = 8, 8, 4                         # ImGui's window padding and the room between two items
FONT_W, FONT_H, FRAME_H = 7, 13, 19                 # a letter, a line of text, a field or button
GROUP_H, PART_H, INDENT = 30, 25, 14               # a heading of a group, of a part of it; how far a part goes in
BAR_W, GRAB_W, ROUND = 14, 10, 4                    # scrollbar, slider grab, corners
WHEEL_PX, ROW_H, ROWS = 65, FONT_H + GAP_Y, 8       # one notch of the wheel; a row of a list; rows a list shows
BLINK_S, VIEW_S, DOUBLE_S = 0.5, 0.25, 0.3
FOOT_SIZE = 0.8                                     # the small letters at the bottom of the window

BACK = bc.NAVY[:3] + (1.0,)
FIELD, HEAD = bc.rgba("#1E314B"), bc.rgba("#233A5A")
DIM = bc.GREY[:3] + (0.65,)
WASH, MARK = (1.0, 1.0, 1.0, 0.09), bc.BLUE[:3] + (0.45,)


def _inside(rect, x, y):
    return rect[0] <= x < rect[2] and rect[1] <= y < rect[3]


# -- the clipboard: the system's on Windows (as ImGui's own), elsewhere one of our own (as ImGui there)
_own_clip = [""]


def _win_clipboard(put=None):
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    for fn, res, args in ((u.OpenClipboard, ctypes.c_int, [ctypes.c_void_p]), (u.GetClipboardData, ctypes.c_void_p, [ctypes.c_uint]),
                          (u.SetClipboardData, ctypes.c_void_p, [ctypes.c_uint, ctypes.c_void_p]),
                          (k.GlobalAlloc, ctypes.c_void_p, [ctypes.c_uint, ctypes.c_size_t]),
                          (k.GlobalLock, ctypes.c_void_p, [ctypes.c_void_p]), (k.GlobalUnlock, ctypes.c_int, [ctypes.c_void_p])):
        fn.restype, fn.argtypes = res, args
    if not u.OpenClipboard(None):
        return ""
    try:
        if put is None:
            handle = u.GetClipboardData(13)          # CF_UNICODETEXT
            at = handle and k.GlobalLock(handle)
            if not at:
                return ""
            try:
                return ctypes.wstring_at(at)
            finally:
                k.GlobalUnlock(handle)
        data = ctypes.create_unicode_buffer(put)
        handle = k.GlobalAlloc(2, ctypes.sizeof(data))   # GMEM_MOVEABLE
        at = handle and k.GlobalLock(handle)
        if at:
            ctypes.memmove(at, data, ctypes.sizeof(data))
            k.GlobalUnlock(handle)
            u.EmptyClipboard()
            u.SetClipboardData(13, handle)
        return put
    finally:
        u.CloseClipboard()


def clipboard(put=None):
    try:
        if hasattr(ctypes, "windll"):
            return _win_clipboard(put)
    except Exception:                               # noqa - then our own
        pass
    if put is not None:
        _own_clip[0] = put
    return _own_clip[0]


def copy(text: str) -> None:
    """To the system's clipboard, for another program; on Mac and Linux clipboard() stays inside the window."""
    if sys.platform == "win32":
        clipboard(text)
        return
    tools = [["pbcopy"]] if sys.platform == "darwin" else [["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "-ib"]]
    for tool in tools:
        try:
            run = subprocess.Popen(tool, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if run.stdin is not None:
                with run.stdin:
                    run.stdin.write(text.encode("utf-8"))
            return
        except OSError:                             # not there: the next one
            pass


def button_down():
    """Is a mouse button held, wherever the mouse is?  Only Windows tells; elsewhere None."""
    try:
        state = ctypes.windll.user32.GetAsyncKeyState
        return bool(state(1) & 0x8000 or state(2) & 0x8000)
    except Exception:                               # noqa
        return None


class Field:
    """The text field that is being typed in."""

    def __init__(self, ident, text, upper, digits, limit):
        self.ident, self.upper, self.digits, self.limit = ident, upper, digits, limit
        self.text = self.first = text
        self.caret = self.anchor = len(text)
        self.scroll, self.dirty, self.undo = 0, False, []

    def selection(self):
        return min(self.caret, self.anchor), max(self.caret, self.anchor)

    def move(self, to, select=False):
        self.caret = max(0, min(len(self.text), to))
        if not select:
            self.anchor = self.caret

    def put(self, more):
        """Type or paste: it takes the place of what is selected."""
        if self.upper:
            more = more.upper()
        if self.digits:
            more = "".join(ch for ch in more if ch in "0123456789.+-*/")
        more = "".join(ch for ch in more if ch.isprintable())
        a, b = self.selection()
        more = more[:max(0, self.limit - 1 - (len(self.text) - (b - a)))]
        if not more and a == b:
            return
        self.change(self.text[:a] + more + self.text[b:], a + len(more))

    def change(self, text, caret):
        if text != self.text:
            self.undo = (self.undo + [(self.text, self.caret)])[-50:]
            self.text, self.dirty = text, True
        self.caret = self.anchor = max(0, min(len(text), caret))

    def word(self, step):
        """Where Ctrl + left or right goes."""
        at, t = self.caret, self.text
        if step < 0:
            while at > 0 and t[at - 1] == " ":
                at -= 1
            while at > 0 and t[at - 1] != " ":
                at -= 1
        else:
            while at < len(t) and t[at] != " ":
                at += 1
            while at < len(t) and t[at] == " ":
                at += 1
        return at


class Ui:
    """One run of settings_ui.draw lays out every control: the corners go on a canvas (from the top left corner of the
    contents, y down), what can be clicked in hits, an open list in rows."""
    INPUT_TEXT_CHARS_DECIMAL, INPUT_TEXT_CHARS_UPPERCASE = 1, 4

    def __init__(self):
        self.combo, self.field = None, None         # the open list; the active text field
        self.click, self.ended, self.slid = None, {}, None     # what happened, for the next run
        self.canvas, self.hits, self.rows, self.row_focus = None, {}, [], None
        self.room = 0.0                              # the height of the window

    # -- one run
    def begin(self, width, pixel):
        self.canvas = bc.Canvas(width, 0.0, False, pixel)
        self.width, self.hits, self.rows, self.row_focus = width, {}, [], None
        self.left = PAD                              # where a line starts: further in below a heading
        self.x, self.y, self.off, self.high = PAD, PAD, 0, 0
        self.last = (PAD, PAD, 0, 0)                 # x behind the last item, its line's y, offset and height
        self.widths, self.wrap, self.item, self.gone, self.edited = [], False, None, False, False
        self.in_list = None

    def end(self):
        self.height = self.y - GAP_Y + PAD
        self.canvas._close()
        self.click, self.ended, self.slid = None, {}, None

    # -- places
    def _place(self, w, h):
        """An item of this size here; returns its top left corner and goes to the next line."""
        x, y = self.x, self.y
        self.high = max(self.high, h)
        self.last = (x + w, y, self.off, self.high)
        self.x, self.y, self.off, self.high = self.left, y + self.high + GAP_Y, 0, 0
        return x, y

    def same_line(self, pos=0.0):
        end, self.y, self.off, self.high = self.last
        self.x = pos if pos else end + GAP_X

    def _right(self):
        return self.width - PAD

    def _wide(self, default=None):
        w = self.widths[-1] if self.widths else (default or int(self.width * 0.65))
        return w if w > 0 else max(1, self._right() - self.x + w)

    def push_item_width(self, w):
        self.widths.append(w)

    def pop_item_width(self):
        if self.widths:
            self.widths.pop()

    # -- drawing
    def _text(self, x, y, text, col):
        self.canvas.set_cursor_screen_pos((x, y))
        self.canvas.text_colored(text, *col)

    def _box(self, rect, fill, edge=None, round_=ROUND):
        self.canvas.add_rect_filled(rect[0], rect[1], rect[2], rect[3], fill, round_)
        if edge:
            self.canvas.add_rect(rect[0], rect[1], rect[2], rect[3], edge, round_, 0, 1.0)

    def _hit(self, ident, kind, rect, **more):
        self.item = ident
        self.hits[ident] = SimpleNamespace(kind=kind, rect=rect, **more)

    def _clicked(self, ident):
        return self.click == ident

    # -- what settings_ui calls
    def align_text_to_frame_padding(self):
        self.off = 3
        self.high = max(self.high, FRAME_H)

    def push_text_wrap_pos(self, pos=0.0):
        self.wrap = True

    def pop_text_wrap_pos(self):
        self.wrap = False

    def _lines(self, text):
        if not self.wrap:
            return [text]
        room, out = max(1, int((self._right() - self.x) / FONT_W)), []
        for part in text.split("\n"):
            line = ""
            for word in part.split(" "):
                if line and len(line) + 1 + len(word) > room:
                    out.append(line)
                    line = word
                else:
                    line = line + " " + word if line else word
                while len(line) > room:
                    out.append(line[:room])
                    line = line[room:]
            out.append(line)
        return out

    def text_colored(self, text, *col):
        lines = self._lines(text)
        w = max(len(q) for q in lines) * FONT_W
        x, y = self.x, self.y + self.off
        for i, line in enumerate(lines):
            self._text(x, y + i * FONT_H, line, col)
        self._place(w, len(lines) * FONT_H + self.off)

    def text(self, text):
        self.text_colored(text, *bc.INK)

    def text_disabled(self, text):
        self.text_colored(text, *DIM)

    def separator(self):
        self.canvas.add_rect_filled(self.left, self.y, self._right(), self.y + 1, bc.EDGE)
        self.y += GAP_Y                             # as ImGui: the line itself takes no room

    def spacing(self):
        self.y += GAP_Y

    def section(self, ident, title, icon, shown, level=0):
        """A heading with an icon: level 0 = a group, 1 = a part of it.  Returns whether it was clicked; the caller keeps
        what is open.  What follows is written below the title."""
        ident = "head:" + ident
        self.left = PAD
        left, high, size = PAD / 2 + INDENT * level, GROUP_H if level == 0 else PART_H, 22 if level == 0 else 19
        self.y += GAP_Y if level == 0 else 0
        y = self._place(1, high)[1]
        self.left = self.x = PAD + INDENT * (level + 1)
        rect = (left, y, self.width - PAD / 2, y + high)
        self._box(rect, HEAD if level == 0 else FIELD)
        cx, cy = left + 13, y + high / 2.0
        tip = ((cx - 4.5, cy - 2.5, cx + 4.5, cy - 2.5, cx, cy + 4) if shown
               else (cx - 2.5, cy - 4.5, cx + 4, cy, cx - 2.5, cy + 4.5))
        self.canvas.add_triangle_filled(*tip, bc.INK)
        icons.draw(self.canvas, icon, left + 26, cy - size / 2.0, size)
        self._text(left + 34 + size, cy - FONT_H / 2.0, title, bc.INK)
        self._hit(ident, "press", rect)
        return self._clicked(ident)

    def footer(self, *lines: str) -> None:
        """Small grey lines in the middle: at the bottom of the window, or below everything when that is higher."""
        size = min(FOOT_SIZE, (self._right() - PAD) / (max(map(len, lines)) * FONT_W))      # a narrow window: still on one line
        step = FONT_H * size + 2
        self.y = max(self.y + 2 * GAP_Y, self.room - PAD - step * len(lines) - GAP_Y)
        self.canvas.add_rect_filled(PAD, self.y, self._right(), self.y + 1, bc.EDGE)
        self.y += GAP_Y + 1
        self.canvas.set_window_font_scale(size)
        for line in lines:
            self._text((self.width - len(line) * FONT_W * size) / 2.0, self.y, line, bc.GREY)
            self.y += step
        self.canvas.set_window_font_scale(1.0)

    def end_sections(self):
        """What follows belongs to the window again, not to the last section."""
        self.left = self.x = PAD

    def checkbox(self, label, state):
        ident = label
        x, y = self._place(FRAME_H, FRAME_H)
        rect = (x, y, x + FRAME_H, y + FRAME_H)
        self._box(rect, FIELD, bc.SLATE)
        clicked = self._clicked(ident)
        if state:                                   # a tick
            self.canvas.add_line(x + 4, y + 9, x + 8, y + 13, bc.BLUE, 2.5)
            self.canvas.add_line(x + 8, y + 13, x + 15, y + 5, bc.BLUE, 2.5)
        self._hit(ident, "press", rect)
        return clicked, (not state) if clicked else state

    def button(self, label, width=0, height=0):
        shown = label.split("##")[0]
        w, h = width or len(shown) * FONT_W + 8, height or FRAME_H
        x, y = self._place(w, h)
        rect = (x, y, x + w, y + h)
        self._box(rect, FIELD, bc.BLUE, 5)
        self._text(x + (w - len(shown) * FONT_W) / 2.0, y + (h - FONT_H) / 2.0, shown, bc.INK)
        self._hit(label, "press", rect)
        return self._clicked(label)

    def input_text(self, label, value, limit=64, flags=0):
        ident = label
        f = self.field if self.field and self.field.ident == ident else None
        ended = self.ended.get(ident)
        text = f.text if f else ended.text if ended else value
        changed = bool((f or ended) and (f or ended).dirty)
        if f:
            f.dirty = False
        self.gone = ended is not None
        self.edited = bool(ended and ended.text != ended.first)
        info = dict(value=text, upper=bool(flags & self.INPUT_TEXT_CHARS_UPPERCASE),
                    digits=bool(flags & self.INPUT_TEXT_CHARS_DECIMAL), limit=limit)
        shown = label.split("##")[0]
        if self.in_list is not None:                # the filter at the top of an open list
            self.rows.append(SimpleNamespace(ident=ident, label=shown, field=info, selected=False))
            return changed, text
        w = int(self._wide())
        x, y = self._place(w + (len(shown) * FONT_W + 4 if shown else 0), FRAME_H)
        rect = (x, y, x + w, y + FRAME_H)
        self._box(rect, FIELD, bc.BLUE if f else bc.SLATE)
        room = max(1, int((w - 8) / FONT_W))
        skip = 0
        if f:                                       # the caret stays in view
            skip = f.scroll = max(0, min(f.scroll, f.caret), f.caret - room + 1)
        self._text(x + 4, y + 3, text[skip:skip + room], bc.INK)
        if shown:
            self._text(x + w + 4, y + 3, shown, bc.INK)
        self._hit(ident, "field", rect, skip=skip, **info)
        return changed, text

    def slider_float(self, label, value, low, high, form="%.1f"):
        """As slider_int, without steps."""
        return self.slider_int(label, value, low, high, form, whole=False)

    def slider_int(self, label, value, low, high, form="%d", whole=True):
        ident = label
        new = self.slid[1] if self.slid and self.slid[0] == ident else value
        self.gone = self.ended.get(ident) is not None
        self.edited = self.gone and self.ended[ident].text != self.ended[ident].first
        w = int(self._wide())
        x, y = self._place(w, FRAME_H)
        rect = (x, y, x + w, y + FRAME_H)
        self._box(rect, FIELD, bc.SLATE)
        at = x + 2 + (w - 4 - GRAB_W) * (max(low, min(high, new)) - low) / float(high - low or 1)
        self._box((at, y + 2, at + GRAB_W, y + FRAME_H - 2), bc.BLUE, None, 3)
        said = form % new
        self._text(x + (w - len(said) * FONT_W) / 2.0, y + 3, said, bc.INK)
        self._hit(ident, "slider", rect, low=low, high=high, value=new, whole=whole)
        return new != value, new

    def begin_combo(self, label, preview, *flags):
        ident = label
        w = int(self._wide())
        x, y = self._place(w, FRAME_H)
        rect = (x, y, x + w, y + FRAME_H)
        opened = self.combo == ident
        self._box(rect, FIELD, bc.BLUE if opened else bc.SLATE)
        self._text(x + 4, y + 3, preview[:max(0, int((w - FRAME_H - 6) / FONT_W))], bc.INK)
        cx, cy = x + w - FRAME_H / 2.0, y + FRAME_H / 2.0
        self.canvas.add_triangle_filled(cx - 4.5, cy - 2.5, cx + 4.5, cy - 2.5, cx, cy + 3.5, bc.INK)
        self._hit(ident, "combo", rect)
        if opened:
            self.in_list = ident
            self.list_at = rect
        return SimpleNamespace(opened=opened)

    def end_combo(self):
        self.in_list = None

    def selectable(self, label, selected=False, *a):
        clicked = self._clicked(label)
        if clicked:
            self.combo = None                       # a choice closes the list
        self.rows.append(SimpleNamespace(ident=label, label=label.split("##")[0], field=None, selected=selected))
        return clicked, selected

    def set_item_default_focus(self):
        self.row_focus = len(self.rows) - 1

    def is_item_deactivated(self):
        return self.gone

    def is_item_deactivated_after_edit(self):
        return self.gone and self.edited


class Window(bc.Window):
    """A window of X-Plane's own (title bar, move, resize, pop out) with these controls in it.

    draw_ui(ui) lays the controls out; look() gives a value that changes when something shown changed; busy() says that
    draw_ui wants to be run again soon (a field waiting to be saved).  The keyboard is ours only while a text field is
    active; Enter, Esc, a click elsewhere and closing give it back to X-Plane."""

    def __init__(self, xp, geo, title, draw_ui, look, busy=lambda: False, **more):
        self.draw_ui, self.look, self.busy = draw_ui, look, busy
        self.ui = Ui()
        self.events, self.dirty, self.ran, self.looked, self.seen = [], True, False, 0.0, None
        self.scroll, self.list_scroll, self.list_box, self.list_open = 0.0, 0.0, None, None
        self.at, self.at_time, self.at_mouse = None, 0.0, None      # the mouse over us, from the top left corner
        self.grab = None                            # what a held button drags
        self.outside_was, self.tapped, self.pressed_at = True, 0.0, None
        self.layers = {}                            # name -> (what it was made from, canvas)
        self.size = (geo[2] - geo[0], geo[1] - geo[3])
        self.closed = False
        super().__init__(xp, geo, self.draw, "settings window", visible=1, key=self.key_press,
                         decoration=getattr(xp, "WindowDecorationRoundRectangle", 1), layer=xp.WindowLayerFloatingWindows)
        xp.setWindowTitle(self.windowID, title)

    # -- keyboard focus
    def take_keyboard(self):
        self.xp.takeKeyboardFocus(self.windowID)

    def give_keyboard(self):
        if self.windowID is not None and self.xp.hasKeyboardFocus(self.windowID):
            self.xp.takeKeyboardFocus(None)

    def activate(self, ident, info):
        self.end_field()
        self.ui.field = Field(ident, info["value"], info["upper"], info["digits"], info["limit"])
        self.outside_was = True
        self.xp.bringWindowToFront(self.windowID)
        self.take_keyboard()
        self.dirty = True

    def end_field(self):
        """The field is left: its text goes to the next run, the keyboard goes back to X-Plane."""
        f, self.ui.field = self.ui.field, None
        if f is not None:
            self.events.append(("end", f))
            self.dirty = True
        self.give_keyboard()

    def close_list(self):
        if self.ui.combo is not None:
            if self.ui.field and self.ui.field.ident.startswith("filter"):
                self.end_field()
            self.ui.combo, self.dirty = None, True

    def close(self):
        """Save what was still being typed, give the keyboard back and remove the window."""
        try:
            self.end_field()
            self.closed = True
            if any(e[0] == "end" for e in self.events):
                self.run(self.size[0], self.layers.get("pixel", 1.0))
        except Exception as exc:                    # noqa - closing never fails
            self.failed(exc)
        self.give_keyboard()
        self.delete()

    # -- laying out
    def run(self, width, pixel):
        """settings_ui.draw, once for everything that happened, then once more to show the result."""
        events, self.events = self.events, []
        ui = self.ui
        ui.room = self.size[1]
        for kind, what in events + [(None, None)]:
            bar = BAR_W if ui.canvas is not None and ui.height > self.size[1] else 0
            ui.begin(width - bar, pixel)
            if kind == "click":
                ui.click = what
            elif kind == "end":
                ui.ended = {what.ident: what}
            elif kind == "slide":
                ui.slid = what
            try:
                self.draw_ui(ui)
            finally:
                ui.end()
            if (BAR_W if ui.height > self.size[1] else 0) != bar:    # the scrollbar came or went: once more
                ui.begin(width - (BAR_W if not bar else 0), pixel)
                try:
                    self.draw_ui(ui)
                finally:
                    ui.end()
        if ui.combo != self.list_open:              # a list opened or closed
            self.list_open = ui.combo
            self.list_scroll = 0.0
            if ui.combo and ui.row_focus is not None:
                self.list_scroll = max(0.0, (ui.row_focus - ROWS // 2) * ROW_H)
        self.ran = True

    def list_place(self):
        """Where the open list lies in the window (left, top, right, bottom), never outside it: under its box, above it
        when there is more room there."""
        ui = self.ui
        if ui.combo is None or ui.combo not in ui.hits:
            return None
        x0, y0, x1, y1 = ui.hits[ui.combo].rect
        y0, y1 = y0 - self.scroll, y1 - self.scroll
        w, h = self.size
        want = self.list_height() + 2 * PAD - GAP_Y
        most = min(want, ROWS * ROW_H + 2 * PAD - GAP_Y)
        below, above = h - y1, y0
        if most <= below or below >= above:
            return x0, y1, min(x1, w), y1 + max(0, min(most, below))
        return x0, y0 - min(most, above), min(x1, w), y0

    def list_height(self):
        return sum(FRAME_H + GAP_Y if r.field else ROW_H for r in self.ui.rows)

    def list_rows(self):
        """[(row, top, bottom)] of the open list, from the window's top left corner."""
        box = self.list_box
        out, y = [], box[1] + PAD - self.list_scroll
        for row in self.ui.rows:
            h = FRAME_H + GAP_Y if row.field else ROW_H
            out.append((row, y, y + h))
            y += h
        return out

    def limits(self):
        """Keep both scroll places inside what there is to show."""
        self.scroll = max(0.0, min(self.scroll, self.ui.height - self.size[1]))
        self.list_box = self.list_place()
        if self.list_box:
            room = self.list_box[3] - self.list_box[1] - 2 * PAD + GAP_Y
            self.list_scroll = max(0.0, min(self.list_scroll, self.list_height() - room))

    def thumb(self, name):
        """The scrollbar of the window or of the list: (track, thumb) or None."""
        if name == "main":
            x1, y0, y1, total, at = self.size[0], 0, self.size[1], self.ui.height, self.scroll
        else:
            if not self.list_box:
                return None
            x1, y0, y1 = self.list_box[2], self.list_box[1], self.list_box[3]
            total, at = self.list_height() + 2 * PAD - GAP_Y, self.list_scroll
        view = y1 - y0
        if total <= view or view <= 0:
            return None
        high = min(view, max(16.0, view * view / float(total)))
        top = y0 + (view - high) * at / float(total - view)
        return (x1 - BAR_W, y0, x1, y1), (x1 - BAR_W + 3, top + 2, x1 - 3, top + high - 2)

    def drag_bar(self, name, y):
        bar = self.thumb(name)
        if not bar:
            return
        (_, y0, _, y1), (_, top, _, bottom) = bar
        total = self.ui.height if name == "main" else self.list_height() + 2 * PAD - GAP_Y
        free = (y1 - y0) - (bottom - top + 4)
        at = (y - y0 - self.grab[2]) / free if free > 0 else 0.0
        setattr(self, "scroll" if name == "main" else "list_scroll", max(0.0, min(1.0, at)) * (total - (y1 - y0)))
        self.limits()

    # -- mouse
    def local(self, x, y):
        left, top = self.xp.getWindowGeometry(self.windowID)[:2]
        return x - left, top - y

    def click(self, wid, x, y, status, ref):
        try:
            x, y = self.local(x, y)
            self.at, self.at_time = (x, y), time.time()
            if status == self.xp.MouseDown:
                self.press(x, y)
            elif status == self.xp.MouseDrag:
                self.drag(x, y)
            else:
                self.release(x, y)
        except Exception as exc:                    # noqa - never break X-Plane over a click
            self.failed(exc)
        return 1

    def press(self, x, y):
        ui = self.ui
        if not self.ran:
            return
        self.limits()
        if ui.combo is not None and self.list_box:
            bar = self.thumb("list")
            if bar and _inside(bar[0], x, y):
                self.start_bar("list", bar, y)
            elif _inside(self.list_box, x, y):
                for row, top, bottom in self.list_rows():
                    if top <= y < bottom:
                        if row.field:
                            self.press_field(row.ident, row.field, x, self.list_box[0] + PAD, 0)
                        else:
                            self.grab = ("row", row.ident)
                        break
            else:
                self.close_list()                   # a click elsewhere only closes the list
            return
        bar = self.thumb("main")
        if bar and _inside(bar[0], x, y):
            self.end_field()
            self.start_bar("main", bar, y)
            return
        ident, hit = next(((k, v) for k, v in ui.hits.items() if _inside(v.rect, x, y + self.scroll)), (None, None))
        if hit is not None and hit.kind == "field":
            self.press_field(ident, dict(value=hit.value, upper=hit.upper, digits=hit.digits, limit=hit.limit),
                             x, hit.rect[0], hit.skip)
            return
        self.end_field()
        if hit is None:
            return
        if hit.kind == "slider":
            self.grab = ("slider", ident, Field(ident, str(hit.value), False, False, 0))
            self.drag(x, y)
        else:
            self.grab = ("press", ident)

    def press_field(self, ident, info, x, left, skip):
        ui = self.ui
        again = ui.field is not None and ui.field.ident == ident
        if not again:
            self.activate(ident, info)
            skip = 0
        f = ui.field
        at = skip + int(round((x - left - 4) / float(FONT_W)))
        now = time.time()
        if now - self.tapped < DOUBLE_S and self.pressed_at == ident:      # twice: all of it
            f.anchor, f.caret = 0, len(f.text)
            self.grab = None
        else:
            f.move(at)
            self.grab = ("text", left, skip)
        self.tapped, self.pressed_at = now, ident
        self.dirty = True

    def start_bar(self, name, bar, y):
        top, bottom = bar[1][1] - 2, bar[1][3] + 2
        self.grab = ("bar", name, y - top if top <= y <= bottom else (bottom - top) / 2.0)
        self.drag_bar(name, y)

    def drag(self, x, y):
        g = self.grab
        if not g:
            return
        if g[0] == "bar":
            self.drag_bar(g[1], y)
        elif g[0] == "slider":
            hit = self.ui.hits.get(g[1])
            if hit is None:
                return
            x0, x1 = hit.rect[0] + 2 + GRAB_W / 2.0, hit.rect[2] - 2 - GRAB_W / 2.0
            v = hit.low + (hit.high - hit.low) * max(0.0, min(1.0, (x - x0) / max(1.0, x1 - x0)))
            v = int(round(v)) if hit.whole else round(v, 2)
            if v != hit.value:
                hit.value = v
                g[2].text = str(v)
                self.events.append(("slide", (g[1], v)))
                self.dirty = True
        elif g[0] == "text" and self.ui.field:
            f = self.ui.field
            f.move(g[2] + int(round((x - g[1] - 4) / float(FONT_W))), True)
            self.dirty = True

    def release(self, x, y):
        g, self.grab = self.grab, None
        if not g:
            return
        if g[0] == "slider":
            self.events.append(("end", g[2]))
            self.dirty = True
        elif g[0] == "press":
            hit = self.ui.hits.get(g[1])
            if hit is not None and _inside(hit.rect, x, y + self.scroll):
                if hit.kind == "combo":
                    self.ui.combo = g[1]
                self.events.append(("click", g[1]))
                self.dirty = True
        elif g[0] == "row" and self.list_box:
            if any(row.ident == g[1] and top <= y < bottom for row, top, bottom in self.list_rows()) \
                    and _inside(self.list_box, x, y):
                self.end_field()
                self.events.append(("click", g[1]))
                self.dirty = True

    def wheel(self, wid, x, y, wheel, clicks, ref):
        try:
            if wheel == 0 and self.ran:
                x, y = self.local(x, y)
                self.limits()
                if self.list_box:
                    if _inside(self.list_box, x, y):
                        self.list_scroll -= clicks * WHEEL_PX
                else:
                    self.scroll -= clicks * WHEEL_PX
                self.limits()
        except Exception as exc:                    # noqa
            self.failed(exc)
        return 1

    def cursor(self, wid, x, y, ref):
        try:
            self.at, self.at_time = self.local(x, y), time.time()
            self.at_mouse = tuple(self.xp.getMouseLocationGlobal() or ())
        except Exception:                           # noqa - only the light under the mouse
            pass
        return self.xp.CursorDefault

    def hover(self):
        """Where the mouse is over us, or None: the cursor was just here, or the mouse has not moved since."""
        if self.at and (time.time() - self.at_time < 0.2 or self.at_mouse == tuple(self.xp.getMouseLocationGlobal() or ())):
            return self.at
        return None

    # -- keyboard
    def key_press(self, wid, key, flags, vkey, ref, losing):
        try:
            if losing:                              # X-Plane or another window took it: we do not take it back
                if self.ui.field is not None:
                    self.end_field()
                return
            f, xp = self.ui.field, self.xp
            if f is None or flags & xp.UpFlag:
                return
            code = vkey & 0xFF
            shift, ctrl, alt = flags & xp.ShiftFlag, flags & xp.ControlFlag, flags & xp.OptionAltFlag
            is_ = lambda *names: any(code == getattr(xp, "VK_" + n, -1) & 0xFF for n in names)
            a, b = f.selection()
            if is_("RETURN", "ENTER", "NUMPAD_ENT"):
                self.end_field()
            elif is_("ESCAPE"):
                f.dirty = f.dirty or f.text != f.first
                f.text = f.first
                self.end_field()
            elif is_("TAB"):
                self.next_field(-1 if shift else 1)
            elif is_("BACK"):
                if a == b:
                    a = max(0, a - 1)
                f.change(f.text[:a] + f.text[b:], a)
            elif is_("DELETE"):
                if a == b:
                    b += 1
                f.change(f.text[:a] + f.text[b:], a)
            elif is_("LEFT"):
                f.move(f.word(-1) if ctrl else a if a != b and not shift else f.caret - 1, shift)
            elif is_("RIGHT"):
                f.move(f.word(1) if ctrl else b if a != b and not shift else f.caret + 1, shift)
            elif is_("HOME", "UP"):
                f.move(0, shift)
            elif is_("END", "DOWN"):
                f.move(len(f.text), shift)
            elif ctrl and not alt:
                if is_("A"):
                    f.anchor, f.caret = 0, len(f.text)
                elif is_("C") and a != b:
                    clipboard(f.text[a:b])
                elif is_("X") and a != b:
                    clipboard(f.text[a:b])
                    f.change(f.text[:a] + f.text[b:], a)
                elif is_("V"):
                    f.put(clipboard().split("\n")[0].rstrip("\r"))
                elif is_("Z") and f.undo:
                    text, caret = f.undo.pop()
                    f.text, f.dirty = text, True
                    f.move(caret)
            elif not alt or ctrl:                   # AltGr is ctrl + alt: it types
                ch = chr(key & 0xFF) if key else ""
                if ch.isprintable():
                    f.put(ch)
            self.dirty = True
        except Exception as exc:                    # noqa - never break X-Plane over a key
            self.failed(exc)

    def next_field(self, step):
        fields = [(k, v) for k, v in self.ui.hits.items() if v.kind == "field"]
        now = self.ui.field.ident
        i = next((i for i, (k, _) in enumerate(fields) if k == now), None)
        self.end_field()
        if i is not None:
            ident, hit = fields[(i + step) % len(fields)]
            self.activate(ident, dict(value=hit.value, upper=hit.upper, digits=hit.digits, limit=hit.limit))
            self.ui.field.anchor = 0                # all selected
            self.scroll = min(max(self.scroll, hit.rect[3] - self.size[1] + PAD), hit.rect[1] - PAD)

    def watch_outside(self):
        """A press outside the window leaves the field and closes the list (X-Plane does not tell us: Windows does)."""
        if self.ui.field is None and self.ui.combo is None:
            self.outside_was = True
            return
        down = button_down()
        if down and not self.outside_was and not self.grab and not self.xp.windowIsPoppedOut(self.windowID):
            mouse = self.xp.getMouseLocationGlobal()
            left, top, right, bottom = self.xp.getWindowGeometry(self.windowID)
            if mouse and not (left <= mouse[0] <= right and bottom <= mouse[1] <= top):
                self.end_field()
                self.close_list()
        self.outside_was = bool(down)

    # -- every frame
    def draw(self, wid, ref):
        if self.closed or not self.ready():
            return
        try:
            self.frame()
        except Exception as exc:                    # noqa - never break X-Plane over a picture
            self.ui.field = None
            self.events, self.grab, self.ran, self.dirty = [], None, False, True
            self.ui.canvas = None
            self.layers = {}
            self.failed(exc)
            try:
                self.give_keyboard()
            except Exception:                       # noqa
                pass

    def frame(self):
        GL = gldirect.load()
        if self.quick is None or self.quick.GL is not GL:
            self.quick = airmap.Quick(GL)
        xp, ui, now = self.xp, self.ui, time.time()
        geo = tuple(xp.getWindowGeometry(self.windowID))
        pixel, box = self.pixel(geo)
        size = (geo[2] - geo[0], geo[1] - geo[3])
        # the keyboard: ours only with an active field
        if ui.field is None:
            self.give_keyboard()
        elif not xp.hasKeyboardFocus(self.windowID):
            self.end_field()
        self.watch_outside()
        if size != self.size or pixel != self.layers.get("pixel"):
            self.size, self.dirty = size, True
            self.layers = {"pixel": pixel}
        if now - self.looked >= VIEW_S:
            self.looked, seen = now, self.look()
            if seen != self.seen or self.busy():
                self.seen, self.dirty = seen, True
        if self.dirty:
            self.dirty = False
            self.run(size[0], pixel)
            self.layers = {"pixel": pixel}
        self.limits()
        paint = []
        k = size[0] / float(box[2]) if box[2] > 0 else 1.0

        def clip(x0, y0, x1, y1):                   # a part of the window in screen pixels
            return (box[0] + int(x0 / k), box[1] + int((size[1] - y1) / k),
                    max(0, int((x1 - x0) / k + 0.5)), max(0, int((y1 - y0) / k + 0.5)))

        def layer(name, made_from, make, dy=0.0, where=box):
            got = self.layers.get(name)
            if got is None or got[0] != made_from:
                canvas = bc.Canvas(size[0], size[1], False, pixel)
                make(canvas)
                canvas._close()
                got = self.layers[name] = (made_from, canvas)
            paint.append((got[1].draws(0.0), geo[0], geo[1] + dy, where))

        layer("back", size, lambda c: c.add_rect_filled(0, 0, size[0], size[1], BACK))
        scroll = round(self.scroll / pixel) * pixel
        paint.append((ui.canvas.draws(0.0), geo[0], geo[1] + scroll, box))
        at = self.hover()
        f = ui.field
        blink = int(now / BLINK_S) % 2 == 0
        lit = None
        if at and not self.list_box and not self.grab:
            lit = next((k_ for k_, v in ui.hits.items() if _inside(v.rect, at[0], at[1] + self.scroll)), None)
        in_main = f is not None and f.ident in ui.hits and not self.list_box
        typing = (f.ident, f.selection(), f.caret, f.scroll, blink) if f else None

        def over(c):
            if lit is not None:
                r = ui.hits[lit].rect
                c.add_rect_filled(r[0], r[1], r[2], r[3], WASH, ROUND)
            if in_main:
                self.caret_marks(c, ui.hits[f.ident].rect, f, blink)
        layer("over", (lit, typing, in_main), over, scroll)
        main_bar = self.thumb("main")
        layer("bar", main_bar, lambda c: self.draw_bar(c, main_bar))
        if self.list_box:
            self.draw_list(layer, clip, at, typing, blink)
        bc.paint(self.quick, xp, paint)
        self.drawn = True

    def caret_marks(self, c, rect, f, blink):
        room = max(1, int((rect[2] - rect[0] - 8) / FONT_W))
        x = lambda i: rect[0] + 4 + max(0, min(room, i - f.scroll)) * FONT_W
        a, b = f.selection()
        if a != b:
            c.add_rect_filled(x(a), rect[1] + 2, x(b), rect[3] - 2, MARK)
        if blink:
            c.add_rect_filled(x(f.caret), rect[1] + 3, x(f.caret) + 1, rect[3] - 3, bc.INK)

    @staticmethod
    def draw_bar(c, bar):
        if bar:
            track, thumb = bar
            c.add_rect_filled(track[0], track[1], track[2], track[3], FIELD)
            c.add_rect_filled(thumb[0], thumb[1], thumb[2], thumb[3], bc.SLATE, ROUND)

    def draw_list(self, layer, clip, at, typing, blink):
        """The open list: only the rows in view are made."""
        box, ui = self.list_box, self.ui
        x0, y0, x1, y1 = box
        bar = self.thumb("list")
        right = x1 - (BAR_W if bar else 0)
        shown = [(r, t, b) for r, t, b in self.list_rows() if b > y0 and t < y1]
        lit = next((r.ident for r, t, b in shown if at and x0 <= at[0] < right and t <= at[1] < b and y0 <= at[1] < y1
                    and not r.field), None)
        made = (box, self.list_scroll, ui.canvas, lit, typing, tuple((r.ident, r.selected) for r, _, _ in shown))

        def back(c):
            c.add_rect_filled(x0, y0, x1, y1, BACK, ROUND)

        def rows(c):
            for row, top, bottom in shown:
                if row.field:
                    w = int((x1 - x0) * 0.65)
                    rect = (x0 + PAD, top, x0 + PAD + w, top + FRAME_H)
                    active = ui.field is not None and ui.field.ident == row.ident
                    c.add_rect_filled(rect[0], rect[1], rect[2], rect[3], FIELD, ROUND)
                    c.add_rect(rect[0], rect[1], rect[2], rect[3], bc.BLUE if active else bc.SLATE, ROUND, 0, 1.0)
                    room = max(1, int((w - 8) / FONT_W))
                    skip = 0
                    if active:
                        f = ui.field
                        skip = f.scroll = max(0, min(f.scroll, f.caret), f.caret - room + 1)
                    c.set_cursor_screen_pos((rect[0] + 4, top + 3))
                    c.text_colored((ui.field.text if active else row.field["value"])[skip:skip + room], *bc.INK)
                    c.set_cursor_screen_pos((rect[2] + 4, top + 3))
                    c.text_colored(row.label, *bc.INK)
                    if active:
                        self.caret_marks(c, rect, ui.field, blink)
                    continue
                if row.selected or row.ident == lit:
                    c.add_rect_filled(x0 + PAD - 4, top - 2, right - 4, bottom - 2, bc.SLATE if row.selected else HEAD, ROUND)
                c.set_cursor_screen_pos((x0 + PAD, top))
                c.text_colored(row.label[:max(0, int((right - x0 - PAD - 4) / FONT_W))], *bc.INK)

        def edge(c):
            self.draw_bar(c, bar)
            c.add_rect(x0, y0, x1, y1, bc.BLUE, ROUND, 0, 1.0)

        layer("list_back", box, back)
        layer("list_rows", made, rows, where=clip(x0 + 1, y0 + 1, x1 - 1, y1 - 1))
        layer("list_edge", (box, bar), edge)

