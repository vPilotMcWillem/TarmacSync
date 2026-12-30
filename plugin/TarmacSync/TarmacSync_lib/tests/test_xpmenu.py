"""Plugins > TarmacXP > TarmacSync (xpmenu.py): one menu shared with TarmacPilot, each also alone."""
import sys

import pytest

from TarmacSync import main as TS
from TarmacSync.TarmacSync_lib import xpmenu
from TarmacSync.TarmacSync_lib.tests.test_tarmacsync import write_apt

ME = "TarmacSync"


class Sim:
    """The menus of X-Plane as XPPython3 gives them to its plugins: in the Plugins menu every plugin counts its own lines
    only, other menus are counted as they are, and what a plugin made goes when it is unloaded."""

    def __init__(self):
        self.top, self.menus, self.next, self.commands, self.ran = [], {}, 0, {}, []
        self.lua = set()                # the commands of FlyWithLua scripts

    def face(self, plugin):
        return Face(self, plugin)

    def unload(self, plugin):
        """XPPython3, after XPluginStop: its lines in Plugins and the menus it made."""
        self.top = [line for line in self.top if line["plugin"] != plugin]
        for key in [k for k, m in self.menus.items() if m["plugin"] == plugin]:
            del self.menus[key]

    def seen(self):
        """What the pilot sees: {line in Plugins: the lines of its submenu, None for a line that runs a command}."""
        out = []
        for line in self.top:
            menu = self.menus.get(line.get("menu"))
            out.append((line["name"], None if "command" in line else [x["name"] for x in (menu or {"items": []})["items"]]))
        return out

    def click(self, *path):
        lines = self.top
        for name in path:
            (line,) = [x for x in lines if x["name"] == name]
            if "command" not in line:
                lines = self.menus[line["menu"]]["items"]
        self.ran.append(line["command"])
        for handler, ref in self.commands.get(line["command"], []):
            handler(line["command"], 0, ref)


class Face:
    """xp as one plugin gets it."""

    def __init__(self, sim, plugin):
        self.sim, self.plugin = sim, plugin

    def findPluginsMenu(self):
        return "plugins"

    def findCommand(self, name):
        return name if name in self.sim.lua else None

    def own(self):
        return [x for x in self.sim.top if x["plugin"] == self.plugin]

    def _add(self, menu, line):
        if menu == "plugins":
            self.sim.top.append(line)
            return len(self.own()) - 1
        items = self.sim.menus[menu]["items"]           # a menu that is gone: an error
        items.append(line)
        return len(items) - 1

    def appendMenuItem(self, menu, name, ref):
        return self._add(menu, {"plugin": self.plugin, "name": name})

    def appendMenuItemWithCommand(self, menu, name, command):
        return self._add(menu, {"plugin": self.plugin, "name": name, "command": command})

    def createMenu(self, name, parent, item, handler, ref):
        self.sim.next += 1
        key = "menu%d" % self.sim.next
        self.sim.menus[key] = {"plugin": self.plugin, "items": []}
        self.own()[item]["menu"] = key
        return key

    def destroyMenu(self, menu):
        del self.sim.menus[menu]

    def removeMenuItem(self, menu, index):
        if menu == "plugins":
            self.sim.top.remove(self.own()[index])
        else:
            del self.sim.menus[menu]["items"][index]


# -- the shared menu: this product and the other one (the same file in both), in every order
OTHER = "TarmacPilot" if ME == "TarmacSync" else "TarmacSync"
NAMES = (ME, OTHER)


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.delattr(sys, xpmenu.KEY, raising=False)
    yield
    if hasattr(sys, xpmenu.KEY):
        delattr(sys, xpmenu.KEY)


class Product:
    """One product as XPPython3 handles it: start, frames, stop."""

    def __init__(self, sim, name):
        self.sim, self.name, self.said = sim, name, []
        self.command = name.lower() + "/settings"
        self.start()

    def start(self):
        self.entry = xpmenu.Entry(self.sim.face(self.name), self.name, self.command, self.said.append)
        self.entry.join()

    def stop(self):
        self.entry.leave()
        self.sim.unload(self.name)


def frames(*products):
    for _ in range(3):
        for p in products:
            p.entry.tick()


def one_menu(sim, *names):
    (only,) = sim.seen() if names else ((None,),)
    if names:
        assert only[0] == "TarmacXP" and sorted(only[1]) == sorted(names)
    else:
        assert sim.seen() == [] and sim.menus == {}
    assert len(sim.menus) == (1 if names else 0)
    for name in names:
        sim.click("TarmacXP", name)
        assert sim.ran[-1] == name.lower() + "/settings"


@pytest.mark.parametrize("order", [NAMES, NAMES[::-1]])
def test_both_in_either_order(order):
    sim = Sim()
    first, second = (Product(sim, n) for n in order)
    one_menu(sim, *order)
    frames(first, second)
    one_menu(sim, *order)


@pytest.mark.parametrize("name", NAMES)
def test_each_alone_and_nothing_left(name):
    sim = Sim()
    p = Product(sim, name)
    frames(p)
    one_menu(sim, name)
    p.stop()
    one_menu(sim)


@pytest.mark.parametrize("order", [NAMES, NAMES[::-1]])
@pytest.mark.parametrize("gone", NAMES)
def test_one_stops_the_other_stays_the_last_takes_the_menu(order, gone):
    sim = Sim()
    products = {n: Product(sim, n) for n in order}
    products[gone].stop()
    (stays,) = [p for n, p in products.items() if n != gone]
    frames(stays)
    one_menu(sim, stays.name)
    stays.stop()
    one_menu(sim)


@pytest.mark.parametrize("order", [NAMES, NAMES[::-1]])
@pytest.mark.parametrize("stopping", [NAMES, NAMES[::-1]])
def test_all_reloaded_again_and_again(order, stopping):
    sim = Sim()
    products = {n: Product(sim, n) for n in order}
    for _ in range(3):
        for n in stopping:
            products[n].stop()
        one_menu(sim)
        for n in order:
            products[n].start()
        frames(*products.values())
        one_menu(sim, *order)


@pytest.mark.parametrize("who", NAMES)
@pytest.mark.parametrize("stopped", [True, False])
def test_one_reloaded_also_one_that_never_stopped(who, stopped):
    sim = Sim()
    products = {n: Product(sim, n) for n in NAMES}
    for _ in range(3):
        if stopped:
            products[who].stop()
        else:
            sim.unload(who)                 # XPPython3 cleans up, XPluginStop was never reached
        products[who].start()
        frames(*products.values())
        one_menu(sim, *NAMES)
    for p in products.values():
        p.stop()
    one_menu(sim)


@pytest.mark.parametrize("how", ["appendMenuItem raises", "createMenu gives none", "the line in it fails"])
def test_without_the_shared_menu_an_own_line_logged_once(monkeypatch, how):
    sim = Sim()
    real = Face.appendMenuItemWithCommand

    def broken(*a):
        raise RuntimeError("no menus")

    if how == "appendMenuItem raises":
        monkeypatch.setattr(Face, "appendMenuItem", broken)
    elif how == "createMenu gives none":
        monkeypatch.setattr(Face, "createMenu", lambda *a: None)
    else:
        monkeypatch.setattr(Face, "appendMenuItemWithCommand",
                            lambda self, menu, *a: -1 if menu != "plugins" else real(self, menu, *a))
    p = Product(sim, ME)
    frames(p)
    assert sim.seen() == [(ME, None)] and sim.menus == {} and len(p.said) == 1
    sim.click(ME)
    assert sim.ran == [p.command]
    p.stop()
    assert sim.seen() == []


def test_no_menu_at_all_never_stops_the_plugin():
    class Dead:
        def __getattr__(self, name):
            def broken(*a):
                raise RuntimeError("broken")
            return broken

    said = []
    entry = xpmenu.Entry(Dead(), ME, "x", said.append)
    entry.join()
    entry.tick()
    entry.leave()
    assert len(said) == 1


# -- TarmacView: a FlyWithLua script, it only has its command
@pytest.fixture
def clock(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(xpmenu.time, "monotonic", lambda: now[0])
    return now


def with_view(sim, *names):
    """One TarmacXP with these products and View, each line once; View's line runs View's own command."""
    (title, lines), = sim.seen()
    assert title == "TarmacXP" and sorted(lines) == sorted(names + ("TarmacView",)) and len(sim.menus) == 1
    for name in names:
        sim.click("TarmacXP", name)
        assert sim.ran[-1] == name.lower() + "/settings"
    sim.click("TarmacXP", "TarmacView")
    assert sim.ran[-1] == "FlyWithLua/TarmacView/toggle_settings"


@pytest.mark.parametrize("order", [NAMES, NAMES[::-1]])
@pytest.mark.parametrize("gone", NAMES)
def test_view_there_from_the_start_and_after_one_stops(clock, order, gone):
    sim = Sim()
    sim.lua.add(xpmenu.VIEW_COMMAND)
    products = {n: Product(sim, n) for n in order}
    frames(*products.values())
    with_view(sim, *NAMES)
    products[gone].stop()
    (stays,) = [p for n, p in products.items() if n != gone]
    frames(stays)                           # no wait: a menu made anew has View at once
    with_view(sim, stays.name)
    stays.stop()
    assert sim.seen() == [] and sim.menus == {}


@pytest.mark.parametrize("order", [NAMES, NAMES[::-1]])
def test_view_that_comes_later_is_found_once(clock, order):
    sim = Sim()
    products = [Product(sim, n) for n in order]
    frames(*products)
    one_menu(sim, *order)
    sim.lua.add(xpmenu.VIEW_COMMAND)        # FlyWithLua loads, or its scripts are loaded again
    frames(*products)
    one_menu(sim, *order)                   # not looked for in every frame
    for _ in range(3):
        clock[0] += xpmenu.VIEW_EVERY
        frames(*products)
        with_view(sim, *order)


def test_view_stays_one_line_when_all_and_one_are_reloaded(clock):
    sim = Sim()
    sim.lua.add(xpmenu.VIEW_COMMAND)
    products = {n: Product(sim, n) for n in NAMES}
    for _ in range(3):
        for n in NAMES:
            products[n].stop()
            frames(*(p for p in products.values() if p.entry.joined))
        assert sim.seen() == [] and sim.menus == {}
        for n in NAMES:
            products[n].start()
        with_view(sim, *NAMES)
        for n in NAMES:
            products[n].stop()
            products[n].start()
            clock[0] += xpmenu.VIEW_EVERY
            frames(*products.values())
            with_view(sim, *NAMES)


def test_a_view_line_that_fails_leaves_the_rest_and_is_logged_once(clock, monkeypatch):
    sim = Sim()
    sim.lua.add(xpmenu.VIEW_COMMAND)
    real = Face.appendMenuItemWithCommand
    monkeypatch.setattr(Face, "appendMenuItemWithCommand",
                        lambda self, menu, name, c: -1 if name == "TarmacView" else real(self, menu, name, c))
    p = Product(sim, ME)
    for _ in range(3):
        clock[0] += xpmenu.VIEW_EVERY
        frames(p)
    one_menu(sim, ME)
    assert len(p.said) == 1


# -- the plugin itself
def test_the_plugin_opens_its_settings_from_the_menu_and_makes_it_anew(tmp_path, monkeypatch):
    sim, opened = Sim(), []
    other = Product(sim, OTHER)                                 # it starts first: the menu is its

    class X(Face):
        CommandBegin = 0

        def __getattr__(self, name):
            return lambda *a, **k: None

        def getSystemPath(self):
            return write_apt(tmp_path)

        def createCommand(self, name, text):
            return name

        def registerCommandHandler(self, command, handler, before, ref):
            sim.commands.setdefault(command, []).append((handler, ref))

    monkeypatch.setattr(TS, "xp", X(sim, ME))
    monkeypatch.setattr(TS.PythonInterface, "open_settings", lambda self: opened.append(1))
    p = TS.PythonInterface()
    p.XPluginStart()
    assert sim.seen() == [("TarmacXP", [OTHER, ME])]
    sim.click("TarmacXP", ME)
    assert opened == [1]
    other.stop()
    assert sim.seen() == []
    p.refs = {k: None for k in ("lat", "lon", "elev", "gs", "hdg", "ias", "vs", "gnd", "local")}
    monkeypatch.setattr(X, "getDatad", lambda *a: 1 / 0, raising=False)       # the loop goes no further
    p.loop(0.5, 0.5, 1, None)
    one_menu(sim, ME)
    p.XPluginStop()
    sim.unload(ME)
    one_menu(sim)
