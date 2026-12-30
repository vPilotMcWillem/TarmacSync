"""The OpenGL library to draw with.  With LuminaXP (NVIDIA DLSS) X-Plane draws through Zink, its own opengl32.dll, while
PyOpenGL uses the one of Windows: no context is active there and everything drawn is lost without an error.  Then the calls
go straight into the opengl32.dll that does have the active context.  In every other case: PyOpenGL, as it is."""
import ctypes
import os
import sys
import time
from ctypes import c_float, c_int, c_ubyte, c_uint, c_void_p, wintypes
from typing import Any

_chosen: Any = None                 # None: not known yet; False: PyOpenGL; else the Direct to draw with
_told = False
TRIES = 100                         # draws without an active context before one line in the log and a slower look
_misses, _next = 0, 0.0             # looks that found no context; after TRIES of them: not before this time
_seen: list[str] = []               # the opengl32.dll files of the last look

SIGNATURES: dict[str, tuple[Any, ...]] = {          # name -> the arguments; every call used by this plugin (OpenGL 1.1)
    "glBegin": (c_uint,), "glEnd": (), "glVertex2f": (c_float, c_float), "glColor4f": (c_float,) * 4,
    "glColorPointer": (c_int, c_uint, c_int, c_void_p), "glVertexPointer": (c_int, c_uint, c_int, c_void_p),
    "glDrawArrays": (c_uint, c_int, c_int), "glEnable": (c_uint,), "glDisable": (c_uint,), "glIsEnabled": (c_uint,),
    "glEnableClientState": (c_uint,), "glDisableClientState": (c_uint,), "glLineWidth": (c_float,), "glPointSize": (c_float,),
    "glMatrixMode": (c_uint,), "glPushMatrix": (), "glPopMatrix": (), "glTranslatef": (c_float,) * 3,
    "glRotatef": (c_float,) * 4, "glScalef": (c_float,) * 3, "glScissor": (c_int,) * 4, "glPushAttrib": (c_uint,),
    "glPopAttrib": (), "glPushClientAttrib": (c_uint,), "glPopClientAttrib": ()}


class Direct:
    """What this plugin uses of OpenGL.GL, bound to one given opengl32.dll; the constants are PyOpenGL's."""
    direct = True

    def __init__(self, lib: Any, constants: Any) -> None:
        self.lib, self.constants = lib, constants
        for name, kinds in SIGNATURES.items():
            result = c_ubyte if name == "glIsEnabled" else None
            setattr(self, name, ctypes.WINFUNCTYPE(result, *kinds)((name, lib)))

    def __getattr__(self, name: str) -> Any:
        if name.startswith("GL_"):
            return getattr(self.constants, name)
        raise AttributeError(name)


def _loaded() -> list[tuple[str, Any]]:
    """(path, library) of every opengl32.dll in this process; nothing is loaded here."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)         # our own: the argument types touch no one else
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.K32EnumProcessModules.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.HMODULE), wintypes.DWORD,
                                             ctypes.POINTER(wintypes.DWORD))
    kernel.GetModuleFileNameW.argtypes = (wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD)
    modules, needed = (wintypes.HMODULE * 4096)(), wintypes.DWORD()
    if not kernel.K32EnumProcessModules(kernel.GetCurrentProcess(), modules, ctypes.sizeof(modules), ctypes.byref(needed)):
        raise ctypes.WinError(ctypes.get_last_error())
    found, path = [], ctypes.create_unicode_buffer(32768)
    for handle in modules[:min(len(modules), needed.value // ctypes.sizeof(wintypes.HMODULE))]:
        if kernel.GetModuleFileNameW(handle, path, len(path)) and os.path.basename(path.value).lower() == "opengl32.dll":
            lib = ctypes.WinDLL(path.value, handle=handle)
            lib.wglGetCurrentContext.restype = c_void_p
            found.append((path.value, lib))
    return found


def _short(path: str) -> str:
    """For the log: from X-Plane's Resources folder on; never the user's own folder."""
    at = path.lower().find("\\resources\\")
    if at >= 0:
        return path[at + 1:]
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path.lower().startswith(home.lower() + "\\") else path


def _find(constants: Any) -> Any:
    """None: no active context now, look again at the next frame.  False: PyOpenGL.  Else: the Direct."""
    libs = _loaded()
    _seen[:] = [_short(path) for path, _ in libs]
    active = [(path, lib) for path, lib in libs if lib.wglGetCurrentContext()]
    if not active:
        return None
    if len(libs) == 1:                                  # only one OpenGL: nothing to choose
        print(f"TarmacSync: OpenGL: PyOpenGL as usual, the only opengl32.dll is {_seen[0]}")
        return False
    system = os.path.join(os.environ.get("SystemRoot", ""), "System32", "opengl32.dll").lower()
    path, lib = next((a for a in active if a[0].lower() != system), active[0])
    direct = Direct(lib, constants)
    print(f"TarmacSync: OpenGL: drawing with {_short(path)}")
    return direct


def load() -> Any:
    """What to draw with now."""
    global _chosen, _told, _misses, _next
    from OpenGL import GL
    if sys.platform != "win32":
        return GL
    if _chosen is None and (_misses < TRIES or time.monotonic() >= _next):
        _next = time.monotonic() + 1.0
        try:
            _chosen = _find(GL)
        except Exception as exc:                        # noqa - then as before
            if not _told:
                _told = True
                print(f"TarmacSync: OpenGL library for LuminaXP not found, drawing as before: {exc!r}")
        if _chosen is None:
            _misses += 1
            if _misses == TRIES and not _told:
                print(f"TarmacSync: OpenGL: no opengl32.dll has an active context after {TRIES} draws, looking once a "
                      f"second from now; loaded: {', '.join(_seen) or 'none'}")
    return GL if _chosen is None or _chosen is False else _chosen
