#!/usr/bin/env python3
"""Put the Tarmac brand icons into TarmacSync.user.js and install.html.

Usage:  python3 tools/brand_icons.py [TarmacXP folder]        (default: ../TarmacXP next to this project)

The icons are never drawn here: they are copied from the brand project TarmacXP
(<product>/icon and <product>/features). Run this again after an icon has changed there."""
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICONS = {
    "sync": "TarmacSync/icon/TarmacSync_icon.svg",
    "flight": "TarmacSync/features/sync_real_flight_data.svg",
    "log": "TarmacSync/features/sync_debug_log.svg",
    "key": "TarmacSync/features/sync_load_key.svg",
    "mode": "TarmacPilot/features/pilot_wayfinder.svg",
    "extension": "TarmacSync/features/sync_browser_extension.svg",
    "taxibar": "TarmacSync/features/sync_taxi_bar.svg",
}
IN_SCRIPT = ("sync", "flight", "log", "key", "mode")


def tree(el):
    """[name, attributes, children...] of an SVG element."""
    return [el.tag.split("}")[1], dict(el.attrib)] + [tree(c) for c in el]


def replace(text, start, end, new):
    a = text.index(start) + len(start)
    return text[:a] + new + text[text.index(end, a):]


def edit(name, change):
    path = os.path.join(HERE, name)
    with open(path, encoding="utf-8", newline="") as fh:
        raw = fh.read()
    nl = "\r\n" if "\r\n" in raw else "\n"
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(change(raw.replace("\r\n", "\n")).replace("\n", nl))


def main(brand):
    svg = {}
    for key, rel in ICONS.items():
        with open(os.path.join(brand, rel), encoding="utf-8") as fh:
            svg[key] = fh.read().strip()

    def script(text):
        rows = ["    %s: %s,\n" % (k, json.dumps(tree(ET.fromstring(svg[k])), separators=(",", ":"))) for k in IN_SCRIPT]
        return replace(text, "// brand icons: start (made by tools/brand_icons.py, do not edit)\n", "    // brand icons: end", "".join(rows))

    def page(text):
        count = iter(range(1, 1000))

        def one(m):                                 # every copy gets its own ids
            key, prefix = m.group(1), "i%d-" % next(count)
            s = svg[key].replace('id="', 'id="' + prefix).replace("url(#", "url(#" + prefix)
            s = re.sub(r"\s*\n\s*", "", s).replace("<svg ", '<svg aria-hidden="true" ', 1)
            return "<!-- icon:%s -->%s<!-- /icon -->" % (key, s)
        return re.sub(r"<!-- icon:(\w+) -->.*?<!-- /icon -->", one, text, flags=re.S)

    edit("TarmacSync.user.js", script)
    edit("install.html", page)
    print("icons:", ", ".join(ICONS))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "TarmacXP"))
