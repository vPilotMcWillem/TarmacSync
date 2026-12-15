#!/usr/bin/env python3
"""Make Screenshots/TarmacSync_Infographic.png and Documentation/TarmacSync_Guide.pdf.

Usage:  python3 tools/make_docs.py [TarmacXP folder]          (default: ../TarmacXP next to this project)
Needs:  Google Chrome, an internet connection (the Inter font) and  pip install markdown

Sources: Documentation/infographic.html, Documentation/TarmacSync_MANUAL.md and the brand project TarmacXP."""
import base64
import os
import re
import shutil
import subprocess
import sys
import tempfile

import markdown

from brand_icons import HERE, ICONS

DOC = os.path.join(HERE, "Documentation")
SHOT = os.path.join(HERE, "Screenshots")
EXTRA = {"stand": "TarmacPilot/features/pilot_to_your_stand.svg"}
WORDMARK = "TarmacSync/logo/TarmacSync_wordmark_dark.svg"
CHROME = next((c for c in (shutil.which("google-chrome"), shutil.which("chrome"), r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                           "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome") if c and os.path.isfile(c)), None)


def uri(path):
    with open(path, "rb") as fh:
        return "data:image/svg+xml;base64," + base64.b64encode(fh.read()).decode()


def chrome(html, *args):
    """Render html from inside Documentation, so its relative links work."""
    page = os.path.join(DOC, "_page.html")
    with open(page, "w", encoding="utf-8") as fh:
        fh.write(html)
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
            subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--user-data-dir=" + profile, "--virtual-time-budget=8000",
                            *args, "file:///" + page.replace(os.sep, "/").lstrip("/")], check=True, capture_output=True, timeout=90)
    finally:
        os.remove(page)


CSS = """@page{size:A4;margin:18mm 16mm} @page full{margin:0}
*{box-sizing:border-box} body{font:10.5pt/1.5 Inter,sans-serif;color:#16243F;margin:0;-webkit-print-color-adjust:exact}
.cover,.info{page:full;break-after:page;width:210mm;height:296.5mm;background:linear-gradient(#16243F,#0A0F1C);display:flex;align-items:center;justify-content:center;overflow:hidden}
.cover img{width:210mm} .info img{width:198mm}
h1{font-size:23pt;font-weight:800;font-style:italic;border-bottom:3px solid #FFB323;padding-bottom:8px} h2{font-size:15pt;border-left:5px solid #1E8CFF;padding-left:9px;margin:22px 0 10px;break-after:avoid}
code{font-size:9pt;background:#E9EFF5;border-radius:4px;padding:1px 4px;overflow-wrap:anywhere} pre{background:#16243F;color:#EDFAFF;border-radius:8px;padding:10px 14px} pre code{background:none;color:inherit}
table{width:100%;border-collapse:collapse;margin:10px 0} th{background:#16243F;color:#EDFAFF;text-align:left} th,td{padding:6px 8px;border-bottom:1px solid #D6DEE6;vertical-align:top} tr{break-inside:avoid}
a{color:#0F5FD6} blockquote{margin:12px 0;padding:8px 14px;border-left:4px solid #FFB323;background:#E9EFF5} hr{border:0;border-top:1px solid #D6DEE6} footer{margin-top:26px;border-top:1px solid #D6DEE6;padding-top:8px;font-size:9pt;color:#4A5568}"""


def main(brand):
    with open(os.path.join(DOC, "infographic.html"), encoding="utf-8") as fh:
        page = fh.read()
    icons = dict(ICONS, **EXTRA)
    page = re.sub(r"\{\{icon:(\w+)\}\}", lambda m: uri(os.path.join(brand, icons[m.group(1)])) if m.group(1) in icons else m.group(0), page)
    page = page.replace("{{wordmark}}", uri(os.path.join(brand, WORDMARK)))
    chrome(page, "--window-size=1680,1160", "--force-device-scale-factor=2", "--screenshot=" + os.path.join(SHOT, "TarmacSync_Infographic.png"))

    with open(os.path.join(DOC, "TarmacSync_MANUAL.md"), encoding="utf-8") as fh:
        body = markdown.markdown(fh.read(), extensions=["tables", "fenced_code", "toc", "sane_lists"], tab_length=3)
    chrome('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>TarmacSync for SimBrief — User Manual</title>'
           '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:ital,wght@0,400;0,600;0,700;0,800;1,400;1,800&display=block"><style>' + CSS + "</style></head><body>"
           '<div class="cover"><img src="../Screenshots/TarmacSync_main.png"></div><div class="info"><img src="../Screenshots/TarmacSync_Infographic.png"></div>'
           + body + "<footer>TarmacSync · part of TarmacXP · github.com/vPilotMcWillem/TarmacSync</footer></body></html>",
           "--no-pdf-header-footer", "--print-to-pdf=" + os.path.join(DOC, "TarmacSync_Guide.pdf"))
    print("infographic and guide made")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "TarmacXP"))
