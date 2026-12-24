#!/usr/bin/env python3
"""Build the X-Plane install zip that install.html offers.

Usage:  python3 tools/make_install_zip.py <output.zip>

The paths in the zip start at the X-Plane 12 folder, so unpacking it there puts every file in place.
The guide (PDF) and the manual go into the TarmacSync folder too (see shipped_docs.py).
The Pages workflow runs this on every push, so the zip is never older than the page."""
import os
import sys
import zipfile

from shipped_docs import shipped_docs

PLUGIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plugin")
TARGET = "Resources/plugins/PythonPlugins/"
SKIP = {"__pycache__", "tests"}


def main(out):
    files = [("PI_TarmacSync.py", os.path.join(PLUGIN, "PI_TarmacSync.py"))]
    for root, dirs, names in os.walk(os.path.join(PLUGIN, "TarmacSync")):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith("."))
        for name in sorted(names):
            if not name.startswith(".") and not name.endswith(".pyc"):
                full = os.path.join(root, name)
                files.append((os.path.relpath(full, PLUGIN).replace(os.sep, "/"), full))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, full in files:
            z.write(full, TARGET + rel)
        docs = shipped_docs()
        for name, data in docs.items():
            z.writestr(TARGET + "TarmacSync/" + name, data, zipfile.ZIP_DEFLATED)
    print("%s: %d files" % (out, len(files) + len(docs)))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
