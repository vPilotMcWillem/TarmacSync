#!/usr/bin/env python3
"""The guide, the install guide and the manual as they go into every download and the updater.

Usage:  python3 tools/shipped_docs.py <folder>      writes the files into that folder

The guides (PDF) go as they are. In the manual, relative links to pictures and files only work inside the
repository, so the copy gets their full GitHub addresses (LF, UTF-8). make_install_zip.py,
make_depot.py and the release workflow all use this, so they ship the same bytes."""
import posixpath
import re
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "Documentation"
GUIDE = "TarmacSync_Guide.pdf"
INSTALL = "TarmacSync_Install_Guide.pdf"
MANUAL = "TarmacSync_MANUAL.md"
RAW = "https://raw.githubusercontent.com/vPilotMcWillem/TarmacSync/main/"
BLOB = "https://github.com/vPilotMcWillem/TarmacSync/blob/main/"
PICTURES = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")
# the target of a Markdown link "](x)" or of an HTML src="x" / href="x", unless it has a scheme or is "#..."
LINK = re.compile(r"""(\]\(|\b(?:src|href)=["'])(?![a-z][a-z0-9+.-]*:|#|//)([^)"'\s]+)""", re.IGNORECASE)


def _absolute(match: "re.Match[str]") -> str:
    """One relative link, seen from Documentation/, as a full address."""
    path, mark, anchor = match.group(2).partition("#")
    rel = posixpath.normpath(path[1:] if path.startswith("/") else posixpath.join("Documentation", path))
    base = RAW if rel.lower().endswith(PICTURES) else BLOB
    return match.group(1) + base + rel + mark + anchor


def shipped_docs() -> dict[str, bytes]:
    """File name -> contents of the documents, ready to ship."""
    text = (DOCS / MANUAL).read_bytes().decode("utf-8").replace("\r\n", "\n")
    return {GUIDE: (DOCS / GUIDE).read_bytes(), INSTALL: (DOCS / INSTALL).read_bytes(), MANUAL: LINK.sub(_absolute, text).encode("utf-8")}


def main(folder: str) -> None:
    """Write the documents into the folder, which is made if needed."""
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    for name, data in shipped_docs().items():
        (out / name).write_bytes(data)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
