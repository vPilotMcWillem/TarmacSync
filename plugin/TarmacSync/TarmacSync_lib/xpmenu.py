"""Plugins > TarmacXP > <product>: one submenu shared by the Tarmac plugins, each usable on its own.

TarmacSync and TarmacPilot hold the same copy of this file and never import each other.  All plugins of XPPython3 run in
one Python, so they meet in a plain dict on `sys`: change its form in both copies or not at all.  A line runs an X-Plane
command, so no plugin ever calls into another.  XPPython3 takes a menu away when the plugin that made it is unloaded: then
the next tick of a plugin that stays makes it anew.  When the shared menu cannot be made: an own line in Plugins.
TarmacView (FlyWithLua) is left as it is: the plugins give it its line, once its command is there."""
import sys
import time

TITLE = "TarmacXP"
KEY = "_tarmacxp_menu"
VIEW = "TarmacView"
VIEW_COMMAND = "FlyWithLua/TarmacView/toggle_settings"      # made by View itself, never here
VIEW_EVERY = 3.0                                            # seconds between two looks: FlyWithLua may load later


def shared():
    """owner: who made the menu; slot: its line in Plugins, as the owner counts; items: who has a line in it, in order."""
    st = getattr(sys, KEY, None)
    if st is None:
        st = {"owner": None, "menu": None, "slot": None, "items": []}
        setattr(sys, KEY, st)
    return st


def forget():
    shared().update(owner=None, menu=None, slot=None, items=[])


def made(index):
    """The index X-Plane gave a new line."""
    if index is None or (isinstance(index, int) and index < 0):
        raise RuntimeError("no menu line")
    return index


class Entry:
    """The line of one product."""

    def __init__(self, xp, name, command, log):
        self.xp, self.name, self.command, self.log = xp, name, command, log
        self.joined, self.own = False, None         # own: the line in Plugins itself, when the shared menu failed
        self.look_at, self.no_view = 0.0, False

    def join(self):
        """At XPluginStart.  Never raises."""
        if shared()["owner"] == self.name:          # left by a load that never stopped: XPPython3 took that menu away
            forget()
        self.joined = True
        self.tick()

    def tick(self):
        """From the flight loop: makes the menu or the line when it is not there.  Never raises."""
        if not self.joined or self.own is not None:
            return
        st = shared()
        if self.name not in st["items"]:
            try:
                if st["owner"] is None:
                    self._make(st)
                made(self.xp.appendMenuItemWithCommand(st["menu"], self.name, self.command))
                st["items"].append(self.name)
            except Exception as exc:                # noqa - a menu never stops a plugin
                self._fall_back(exc)
                return
        self._view(st)

    def _view(self, st):
        """The line of TarmacView, by whichever plugin looks first."""
        if VIEW in st["items"] or self.no_view or time.monotonic() < self.look_at:
            return
        self.look_at = time.monotonic() + VIEW_EVERY
        try:
            command = self.xp.findCommand(VIEW_COMMAND)
            if command is not None:
                made(self.xp.appendMenuItemWithCommand(st["menu"], VIEW, command))
                st["items"].append(VIEW)
        except Exception as exc:                    # noqa - our own line stays
            self.no_view = True
            self.log("no %s line in the %s menu: %r" % (VIEW, TITLE, exc))

    def _make(self, st):
        pm = self.xp.findPluginsMenu()
        slot = made(self.xp.appendMenuItem(pm, TITLE, 0))
        menu = self.xp.createMenu(TITLE, pm, slot, None, None)
        if menu is None:
            self.xp.removeMenuItem(pm, slot)
            raise RuntimeError("no menu")
        st.update(owner=self.name, menu=menu, slot=slot, items=[])
        self.look_at = 0.0                          # a new menu: View's line at once

    def _fall_back(self, exc):
        try:
            if shared()["owner"] == self.name:      # made, but no line in it: no empty menu is left
                self._destroy()
            self.own = made(self.xp.appendMenuItemWithCommand(self.xp.findPluginsMenu(), self.name, self.command))
            self.log("no %s menu (%r): own line in the Plugins menu" % (TITLE, exc))
        except Exception as again:                  # noqa
            self.joined = False                     # not tried again: the commands and keys still work
            self.log("no line in the Plugins menu: %r, %r" % (exc, again))

    def _destroy(self):
        st = shared()
        menu, slot = st["menu"], st["slot"]
        forget()
        self.xp.destroyMenu(menu)
        self.xp.removeMenuItem(self.xp.findPluginsMenu(), slot)

    def leave(self):
        """At XPluginStop: our line goes; the whole menu when we made it (another plugin then makes it anew)."""
        self.joined = False
        st = shared()
        try:
            if self.own is not None:
                line, self.own = self.own, None
                self.xp.removeMenuItem(self.xp.findPluginsMenu(), line)
            if st["owner"] == self.name:
                self._destroy()
            elif self.name in st["items"]:
                i = st["items"].index(self.name)    # the lines below move up: the list does the same
                del st["items"][i]
                self.xp.removeMenuItem(st["menu"], i)
        except Exception as exc:                    # noqa
            self.log("menu line not removed: %r" % (exc,))
