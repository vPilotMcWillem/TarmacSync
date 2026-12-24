"""Which Python does the heavy work beside X-Plane.

On Windows the one of XPPython3.  On a Mac that file is not signed, and a Mac with an Apple chip stops such a program at once;
then a Python that is installed on the computer is taken.  Every candidate is really started once, in a thread: X-Plane never waits."""
import glob
import os
import subprocess
import sys
import threading

from .route import netcache

WAIT = "wait"                       # still trying
OLDEST = (3, 10)                    # the code of TarmacSync needs at least this Python
TRY_S = 10.0
PROBE = "import ctypes, lzma, mmap, ssl, sys; sys.exit(sys.version_info[:2] < (%d, %d))" % OLDEST
MAC_CERTIFICATES = "/etc/ssl/cert.pem"
_found: dict[str, str | None] = {}
_trying: dict[str, threading.Thread] = {}


def options() -> list[str]:
    """No settings of X-Plane's own Python for another one."""
    return ["-B"] if sys.platform == "win32" else ["-B", "-E"]


def environment() -> dict[str, str] | None:
    """The Python of python.org knows no certificates of its own on a Mac: then those of the Mac, or https fails."""
    if sys.platform != "darwin" or os.environ.get("SSL_CERT_FILE") or not os.path.isfile(MAC_CERTIFICATES):
        return None
    return dict(os.environ, SSL_CERT_FILE=MAC_CERTIFICATES)


def _version(path: str) -> tuple[int, ...]:
    return tuple(int(n) for n in path.replace("\\", "/").split("/Versions/")[-1].split("/")[0].split(".") if n.isdigit())


def candidates(root: str) -> list[str]:
    """The Python of XPPython3 first, then the installed ones, the newest first.  Never Apple's own /usr/bin/python3: it is too
    old, and without Apple's tools it opens an install window."""
    own = netcache.python_exe(root)
    if sys.platform == "darwin":
        framework = [p for p in glob.glob("/Library/Frameworks/Python.framework/Versions/3.*/bin/python3") if _version(p) >= OLDEST]
        more = sorted(framework, key=_version, reverse=True) + ["/opt/homebrew/bin/python3", "/usr/local/bin/python3"]
    else:
        more = ["/usr/bin/python3", "/usr/local/bin/python3"]
    return ([own] if own else []) + [p for p in more if os.path.isfile(p)]


def starts(exe: str) -> bool:
    try:
        return subprocess.run([exe, *options(), "-c", PROBE], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=TRY_S, check=False).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def find(root: str) -> str | None:
    """The Python to use, WAIT while it is still looked for, or None: the work is done in X-Plane itself."""
    if sys.platform == "win32":
        return netcache.python_exe(root)
    if root in _found:
        return _found[root]
    if root not in _trying:
        def look() -> None:
            _found[root] = next((exe for exe in candidates(root) if starts(exe)), None)
        _trying[root] = threading.Thread(target=look, name="TarmacSync-python", daemon=True)
        _trying[root].start()
    return WAIT
