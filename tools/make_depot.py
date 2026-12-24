#!/usr/bin/env python3
"""Build a SkunkCrafts Updater depot for TarmacSync (static HTTPS hosting).

Usage:  python3 make_depot.py <product folder TarmacSync> <output depot folder>

Writes into the depot: all product files (minus ignorelist), the CRC32
whitelist (path|crc32, oncelist -> -1), the sizes list, the blacklist,
changelog.txt / readme.txt and, LAST, skunkcrafts_updater.cfg (from
skunkcrafts_updater_config.txt with locked|false). The guide (PDF) and the
manual from Documentation/ go into the depot too (see shipped_docs.py). Format per
https://updater.skunkcrafts.com/PUBLISHING.html
"""
import fnmatch, os, shutil, sys, zlib

from shipped_docs import shipped_docs

LOCAL_ONLY = {"skunkcrafts_updater_config.txt", "skunkcrafts_updater_ignorelist.txt",
              "skunkcrafts_updater_oncelist.txt", "skunkcrafts_updater_blacklist.txt",
              "skunkcrafts_updater.cfg", "skunkcrafts_updater_whitelist.txt",
              "skunkcrafts_updater_sizeslist.txt"}


def read_list(path):
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [l.strip() for l in f if l.strip() and not l.lstrip().startswith("#")]


def matches(rel, patterns):
    return any(fnmatch.fnmatch(rel, p) or rel.startswith(p.rstrip("*").rstrip("/") + "/") for p in patterns)


def main(product, out):
    cfg = read_list(os.path.join(product, "skunkcrafts_updater_config.txt"))
    ignore = read_list(os.path.join(product, "skunkcrafts_updater_ignorelist.txt"))
    once = read_list(os.path.join(product, "skunkcrafts_updater_oncelist.txt"))
    black = read_list(os.path.join(product, "skunkcrafts_updater_blacklist.txt"))
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)
    white, sizes = [], []
    for root, dirs, files in os.walk(product):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "__pycache__")
        for fn in sorted(files):
            if fn.startswith(".") or fn.endswith(".pyc"):
                continue
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, product).replace(os.sep, "/")
            if rel in LOCAL_ONLY or matches(rel, ignore):
                continue
            if "|" in rel:
                raise SystemExit("'|' not allowed in path: " + rel)
            data = open(full, "rb").read()
            crc = -1 if matches(rel, once) else (zlib.crc32(data) & 0xFFFFFFFF)
            white.append("%s|%d" % (rel, crc))
            sizes.append("%s|%d" % (rel, len(data)))
            dst = os.path.join(out, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(full, dst)
    for name, data in shipped_docs().items():
        white.append("%s|%d" % (name, zlib.crc32(data) & 0xFFFFFFFF))
        sizes.append("%s|%d" % (name, len(data)))
        with open(os.path.join(out, name), "wb") as f:
            f.write(data)
    nl = "\n"
    open(os.path.join(out, "skunkcrafts_updater_whitelist.txt"), "w", newline=nl).write(nl.join(white) + nl)
    open(os.path.join(out, "skunkcrafts_updater_sizeslist.txt"), "w", newline=nl).write(nl.join(sizes) + nl)
    open(os.path.join(out, "skunkcrafts_updater_blacklist.txt"), "w", newline=nl).write(nl.join(black) + (nl if black else ""))
    # configuration LAST, always unlocked in the published copy
    lines = [l for l in cfg if not l.startswith("locked|")] + ["locked|false"]
    open(os.path.join(out, "skunkcrafts_updater.cfg"), "w", newline=nl).write(nl.join(lines) + nl)
    # the same file in the product folder: it goes into the install package, the updater finds the product by it
    open(os.path.join(product, "skunkcrafts_updater.cfg"), "w", newline=nl).write(nl.join(lines) + nl)
    print("depot: %d files, version %s" % (len(white), next((l.split("|", 1)[1] for l in cfg if l.startswith("version|")), "?")))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
