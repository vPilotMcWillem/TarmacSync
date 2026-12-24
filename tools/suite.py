#!/usr/bin/env python3
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0.
# If a copy of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""One build and one check for TarmacPilot, TarmacView and TarmacSync.

Usage:  python3 tools/suite.py build [repo folder]
        python3 tools/suite.py check [repo folder] [--skip-ocr] [--offline]

build   makes everything that is generated, in one go, with the same steps in every product:
        install page icons, readme.txt, infographic, guide (PDF), updater depot and install zip.
check   fails (exit code 1) when something does not match: versions and texts differ between files,
        a generated file is out of date, the zip or depot is incomplete or misplaced, the infographic
        or the PDF has no readable text, the tag is not on main, extra branches exist.

The repo folder is the product repo (default: the current folder). It holds tools/product.json.
The shared facts (suite name, aircraft, forbidden words) are in tools/suite.json: the same file in TarmacPilot, TarmacView and TarmacSync.
The brand project TarmacXP is only read (icons, logos, OBS files); it sits next to the repo, or set TARMACXP."""
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
XP = os.environ.get("TARMACXP") or os.path.join(os.path.dirname(REPO), "TarmacXP")   # only read: icons, logos and OBS files
PY = sys.executable
ERRORS, WARNINGS = [], []


def jload(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as fh:
        return fh.read().replace("\r\n", "\n")


def run(cmd, cwd, check=True):
    res = subprocess.run(cmd, cwd=cwd, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and res.returncode:
        raise SystemExit("FAILED: %s\n%s%s" % (" ".join(cmd), res.stdout, res.stderr))
    return res


def ok(msg):
    print("  ok    " + msg)


def fail(msg):
    ERRORS.append(msg)
    print("  FAIL  " + msg)


def warn(msg):
    WARNINGS.append(msg)
    print("  warn  " + msg)


class Product:
    def __init__(self, repo):
        self.repo = os.path.abspath(repo)
        self.p = jload(os.path.join(self.repo, "tools", "product.json"))
        self.s = jload(os.path.join(HERE, "suite.json"))
        self.name = self.p["name"]
        self.ver = {k: self.find_version(v) for k, v in self.p["versions"].items()}
        self.release = self.ver["release"]
        self.ver["plain"] = re.sub(r"^\D+", "", self.release)

    def path(self, rel):
        return os.path.join(self.repo, *rel.split("/"))

    def find_version(self, spec):
        m = re.search(spec["regex"], read(self.path(spec["file"])))
        if not m:
            raise SystemExit("No version found in %s" % spec["file"])
        return m.group(1)

    def fmt(self, text):
        return text.format(xp=XP, py=PY, name=self.name, **self.ver)

    def text_of(self, rel):
        full = self.path(rel)
        if rel.lower().endswith(".pdf"):
            return pdf_text(full)
        return read(full)


# ----------------------------------------------------------------------------- build

def build(pr):
    chrome = os.environ.get("CHROME")
    print("Building %s %s" % (pr.name, pr.release))
    for step in pr.p["build"]:
        cmd = [pr.fmt(a) for a in step]
        print("  > " + " ".join(os.path.relpath(a, pr.repo) if os.path.isabs(a) and a.startswith(pr.repo) else a for a in cmd))
        run(cmd, pr.repo)
        if any(a.endswith("make_docs.py") for a in cmd):
            for rel in pr.p.get("pdfs", []):
                normalize_pdf(pr.path(rel))
    print("Done. Now run: check")


def normalize_pdf(path):
    """Chrome writes the time of the build into the PDF. Replace it by a fixed date, so an unchanged guide gives the same bytes."""
    with open(path, "rb") as fh:
        data = fh.read()
    data = re.sub(rb"/(CreationDate|ModDate) ?\(D:\d{14}[^)]*\)", lambda m: b"/" + m.group(1) + b" (D:20260101000000+00'00')", data)
    with open(path, "wb") as fh:
        fh.write(data)


# ----------------------------------------------------------------------------- helpers for check

def pdf_text(path):
    exe = shutil.which("pdftotext")
    if exe:
        return run([exe, "-layout", path, "-"], None).stdout
    try:
        from pypdf import PdfReader
        return "\n".join(p.extract_text() or "" for p in PdfReader(path).pages)
    except ImportError:
        return None


def words(text):
    return re.findall(r"[a-z0-9]{4,}", text.lower())


def html_words(path):
    html = read(path)
    html = re.sub(r"(?s)<(script|style)\b.*?</\1>", " ", html)
    html = re.sub(r"\{\{[^}]*\}\}", " ", html)
    html = re.sub(r"(?s)<[^>]+>", " ", html)
    html = html.replace("&amp;", "&").replace("&nbsp;", " ")
    return words(re.sub(r"&#?\w+;", " ", html))


def tesseract():
    for c in (shutil.which("tesseract"), r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"):
        if c and os.path.isfile(c):
            return c
    return None


def tree(folder):
    out = {}
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d != "__pycache__" and not d.startswith(".")]
        for fn in files:
            full = os.path.join(root, fn)
            with open(full, "rb") as fh:
                out[os.path.relpath(full, folder).replace(os.sep, "/")] = fh.read()
    return out


def git(pr, *args):
    return run(["git", *args], pr.repo, check=False)


# ----------------------------------------------------------------------------- the checks

def check_versions(pr):
    print("Versions")
    for item in pr.p["must_show"]:
        rel, text = item["file"], pr.fmt(item["text"])
        body = pr.text_of(rel)
        if body is None:
            warn("%s: no PDF reader (install poppler pdftotext or pip install pypdf)" % rel)
            continue
        if "head" in item:
            body = body[:item["head"]]
        if text in body:
            ok("%s shows '%s'" % (rel, text))
        else:
            fail("%s does not show '%s'" % (rel, text))


def check_facts(pr):
    print("Shared texts")
    s, key = pr.s, pr.p["key"]
    phrase = s["compat"]["phrase"].lower()
    for rel in pr.p["docs"]:
        body = pr.text_of(rel)
        low = re.sub(r"\s+", " ", body.lower().replace("*", ""))
        if phrase not in low:
            fail("%s: the compatibility text '%s' is missing" % (rel, s["compat"]["phrase"]))
        for bad in s["forbidden"]:
            if bad in body:
                fail("%s: contains '%s' (not allowed, see tools/suite.json)" % (rel, bad))
    for rel in pr.p.get("aircraft_docs", []):
        low = re.sub(r"\s+", " ", pr.text_of(rel).lower().replace("*", ""))
        for ac in s["compat"]["aircraft"].get(key, []):
            if ac.lower() not in low:
                fail("%s: aircraft '%s' is missing" % (rel, ac))
    for rel in pr.p.get("suite_docs", []):
        if s["suite_name"].lower() not in pr.text_of(rel).lower():   # readme.txt has its headings in capitals
            fail("%s: the suite name '%s' is missing" % (rel, s["suite_name"]))
    for rel in pr.p.get("license_docs", []):
        if s["license"] not in pr.text_of(rel):
            fail("%s: does not mention '%s'" % (rel, s["license"]))
    if not [e for e in ERRORS if "compatibility" in e or "aircraft" in e or "suite name" in e or "not allowed" in e]:
        ok("compatibility text, aircraft, suite name and license are the same in %d files" % len(pr.p["docs"]))
    own = pr.p.get("obs_start_screen")       # the OBS files are in the repo itself (public), not in TarmacXP (private)
    obs = own or s["obs"]["start_screen"].format(name=pr.name)
    if not os.path.isfile(pr.path(obs) if own else os.path.join(XP, *obs.split("/"))):
        fail("%s has no %s" % (pr.name if own else "TarmacXP", obs))
    for rel in pr.p.get("obs_docs", []):
        body = pr.text_of(rel)
        if obs not in body:
            fail("%s: start screen path '%s' is missing" % (rel, obs))
        for m in re.findall(r"`(obs/frames/[^`]+)`", body):
            if "." in m and not os.path.isfile(os.path.join(XP, *m.split("/"))):
                fail("%s: '%s' does not exist in TarmacXP" % (rel, m))


def check_links(pr):
    print("Links inside the repo")
    bad = 0
    for rel in pr.p["docs"]:
        if rel.lower().endswith((".pdf", ".txt")):
            continue
        base = os.path.dirname(pr.path(rel))
        for m in re.finditer(r"""(?:\]\(|src="|href=")([^)"#?\s]+)""", read(pr.path(rel))):
            ref = m.group(1)
            if re.match(r"^(https?:|mailto:|data:|\{|#|javascript:|/|\.\./\.\./)", ref) or "{{" in ref:   # ../../ is a GitHub page (releases)
                continue
            zip_spec = pr.p.get("zip", {})
            if zip_spec.get("committed", True) is False and ref == zip_spec["file"]:
                continue   # built by the Pages workflow
            if not os.path.exists(os.path.normpath(os.path.join(base, ref))):
                fail("%s links to '%s', which does not exist" % (rel, ref)); bad += 1
    if not bad:
        ok("every picture and link in the docs exists")


def check_readme_txt(pr):
    spec = pr.p.get("readme_txt")
    if not spec:
        return
    print("readme.txt")
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(pr.repo, os.path.join(tmp, "r"), ignore=shutil.ignore_patterns(".git", "__pycache__", "tests", "plans"))
        work = os.path.join(tmp, "r")
        run([PY, os.path.join("tools", "make_readmes.py")], work)
        for rel in spec["files"]:
            if read(os.path.join(work, *rel.split("/"))) == read(pr.path(rel)):
                ok("%s is made from the README and the manual" % rel)
            else:
                fail("%s is out of date: run build" % rel)


def check_pdf_infographic(pr):
    print("Guide (PDF) and infographic")
    for rel in pr.p.get("pdfs", []):
        text = pdf_text(pr.path(rel))
        if text is None:
            warn("%s: no PDF reader, not checked" % rel); continue
        manual = read(pr.path(pr.p["manual"]))
        heads = [re.sub(r"[*`_]", "", h).strip() for h in re.findall(r"^##\s+(.+)$", manual, re.M)]
        flat = re.sub(r"\s+", " ", text)
        miss = [h for h in heads if re.sub(r"\s+", " ", h) not in flat]
        if miss:
            fail("%s: %d of %d manual chapters are not in the PDF (%s ...): run build" % (rel, len(miss), len(heads), miss[0]))
        elif len(text) < 5000:
            fail("%s has hardly any text" % rel)
        else:
            ok("%s holds all %d chapters of the manual" % (rel, len(heads)))
        mt = words(manual)
        have = set(words(text))
        cov = sum(1 for w in set(mt) if w in have) / max(1, len(set(mt)))
        (ok if cov > 0.97 else fail)("%s: %d%% of the manual's words are in the PDF" % (rel, round(cov * 100)))
    spec = pr.p.get("infographic")
    if not spec:
        return
    png, html = pr.path(spec["png"]), pr.path(spec["html"])
    exe = tesseract()
    if "--skip-ocr" in sys.argv or not exe:
        warn("%s: text not checked (no tesseract; install it, or use a cloud session)" % spec["png"])
        return
    res = run([exe, png, "-", "--psm", "11", "-l", "eng"], None, check=False)
    got = set(words(res.stdout))
    want = html_words(html)
    uniq = sorted(set(want))
    cov = sum(1 for w in uniq if w in got or any(abs(len(w) - len(g)) <= 1 and (w in g or g in w) for g in got if len(g) > 3 and g[:3] == w[:3])) / max(1, len(uniq))
    need = pr.s["infographic_ocr_min"]
    (ok if cov >= need else fail)("%s: %d%% of its words can be read from the picture (needs %d%%)" % (spec["png"], round(cov * 100), round(need * 100)))
    try:
        from PIL import Image
        im = Image.open(png)
        if im.size != tuple(spec["size"]):
            fail("%s is %dx%d, expected %dx%d" % (spec["png"], im.size[0], im.size[1], *spec["size"]))
    except ImportError:
        pass


def check_zip(pr):
    spec = pr.p.get("zip")
    if not spec:
        return
    print("Install zip")
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "x.zip")
        run([PY, os.path.join("tools", "make_install_zip.py"), out], pr.repo)
        with zipfile.ZipFile(out) as z:
            fresh = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
    if spec.get("committed", True):
        zpath = pr.path(spec["file"])
        if not os.path.isfile(zpath):
            fail("%s does not exist" % spec["file"]); return
        with zipfile.ZipFile(zpath) as z:
            have = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
    else:
        have = fresh   # this zip is built by the Pages workflow on every push
    pref = spec["prefix"]
    stray = [n for n in have if not n.startswith(pref)]
    if stray:
        fail("zip: %d files are outside %s (first: %s)" % (len(stray), pref, stray[0]))
    for rel in spec["required"]:
        if pref + rel not in have:
            fail("zip: %s is missing in %s" % (rel, pref))
    for pat in pr.s["clutter"]:
        for n in have:
            if fnmatch.fnmatch(os.path.basename(n), pat):
                fail("zip: clutter %s" % n)
    if set(fresh) != set(have):
        fail("zip: files differ from the sources (%d only in zip, %d only in sources): run build" % (len(set(have) - set(fresh)), len(set(fresh) - set(have))))
    else:
        old = [n for n in have if have[n] != fresh[n]]
        if old:
            fail("zip: %d files are out of date (first: %s): run build" % (len(old), old[0]))
        else:
            ok("%s: %d files, all in %s, same bytes as the sources" % (spec["file"], len(have), pref))
    for html in spec.get("page", []):
        if html.startswith("..") and not os.path.isfile(pr.path(html)):   # the website repo next to this one is not here
            warn("%s: not found, not checked" % html)
            continue
        if spec["file"] not in read(pr.path(html)):
            fail("%s does not point to %s" % (html, spec["file"]))


def check_depot(pr):
    spec = pr.p.get("depot")
    if not spec:
        return
    print("Updater depot")
    committed = tree(pr.path(spec["dir"]))
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "product")
        shutil.copytree(pr.path(spec["product"]), src, ignore=shutil.ignore_patterns("__pycache__"))
        out = os.path.join(tmp, "depot")
        run([PY, os.path.join("tools", "make_depot.py"), src, out], pr.repo)
        fresh = tree(out)
    miss = sorted(set(fresh) - set(committed))
    extra = sorted(set(committed) - set(fresh))
    diff = sorted(n for n in set(fresh) & set(committed) if fresh[n] != committed[n])
    if miss or extra or diff:
        fail("depot %s is not equal to the product: %d missing (%s), %d extra (%s), %d different (%s): run build"
             % (spec["dir"], len(miss), miss[:1], len(extra), extra[:1], len(diff), diff[:1]))
    else:
        ok("%s: %d files, whitelist, sizes and cfg are complete and up to date" % (spec["dir"], len(committed)))
    cfg = committed.get("skunkcrafts_updater.cfg", b"").decode()
    m = re.search(r"^version\|(.+)$", cfg, re.M)
    want = pr.ver[spec.get("version_key", "release")]
    (ok if m and m.group(1).strip() == want else fail)("depot cfg version is '%s', expected '%s'" % (m.group(1).strip() if m else None, want))
    module = re.search(r"^module\|(.+)$", cfg, re.M)
    if module and module.group(1).strip() != spec["module"]:
        fail("depot cfg module is '%s', expected '%s'" % (module.group(1).strip(), spec["module"]))
    for pat in pr.s["clutter"]:
        for n in committed:
            if fnmatch.fnmatch(os.path.basename(n), pat):
                fail("depot: clutter %s" % n)


def check_git(pr, offline):
    print("Git, tag and releases")
    if offline:
        warn("git/GitHub not checked (--offline)"); return
    if git(pr, "rev-parse", "--git-dir").returncode:
        warn("not a git folder"); return
    git(pr, "fetch", "-q", "origin", "main", "--tags")
    head = git(pr, "rev-parse", "HEAD").stdout.strip()
    if git(pr, "merge-base", "--is-ancestor", "HEAD", "origin/main").returncode:
        fail("this folder has commits that are not on origin/main yet")
    elif head != git(pr, "rev-parse", "origin/main").stdout.strip():
        fail("this folder is behind origin/main")
    else:
        ok("this folder equals origin/main (%s)" % head[:7])
    if git(pr, "status", "--porcelain").stdout.strip():
        fail("uncommitted changes: " + git(pr, "status", "--short").stdout.strip().replace("\n", ", ")[:200])
    tag = pr.fmt(pr.p["tag"])
    remote = git(pr, "ls-remote", "--tags", "origin", tag).stdout.strip()
    if not remote:
        fail("tag %s does not exist on GitHub" % tag)
    else:
        git(pr, "fetch", "-q", "origin", "tag", tag)
        if git(pr, "merge-base", "--is-ancestor", tag, "origin/main").returncode:
            fail("tag %s is not on main" % tag)
        else:
            ok("tag %s exists and is on main" % tag)
            spec = pr.p["versions"]["release"]
            old = git(pr, "show", "%s:%s" % (tag, spec["file"])).stdout
            m = re.search(spec["regex"], old)
            if not m or m.group(1) != pr.release:
                fail("tag %s holds version '%s', not '%s'" % (tag, m.group(1) if m else "?", pr.release))
            changed = [f for f in git(pr, "diff", "--name-only", tag, "HEAD", "--", *pr.p["release_files"]).stdout.split() if f]
            if changed:
                warn("%d release files changed since %s (first: %s): publish a new release when you want them delivered" % (len(changed), tag, changed[0]))
            else:
                ok("no release file changed since %s" % tag)
    gh = shutil.which("gh")
    url = git(pr, "remote", "get-url", "origin").stdout.strip()
    m = re.search(r"github\.com[:/]([^/]+/[^/.]+?)(?:\.git)?$", url)
    if gh and m:
        res = run([gh, "api", "repos/%s/releases/tags/%s" % (m.group(1), tag)], pr.repo, check=False)
        if res.returncode:
            fail("GitHub has no release for tag %s" % tag)
        else:
            names = {a["name"] for a in json.loads(res.stdout).get("assets", [])}
            lack = [a for a in pr.p.get("release_assets", []) if a not in names]
            (fail if lack else ok)("GitHub release %s%s" % (tag, " lacks " + ", ".join(lack) if lack else " exists with its files"))
    else:
        warn("gh not available: GitHub release not checked")
    heads = [l.split("refs/heads/")[1] for l in git(pr, "ls-remote", "--heads", "origin").stdout.splitlines()]
    other = [h for h in heads if h != "main"]
    if other:
        fail("%d extra branches on GitHub (rule: only main): %s" % (len(other), ", ".join(other)))
    else:
        ok("only branch main on GitHub")


def check_clutter(pr):
    print("Clutter")
    files = git(pr, "ls-files").stdout.split("\n")
    bad = [f for f in files if f and any(fnmatch.fnmatch(os.path.basename(f), p) for p in pr.s["repo_clutter"])]
    for f in bad:
        fail("%s should not be in the repo" % f)
    if not bad:
        ok("no stray files in git")


def check(pr):
    print("Checking %s %s" % (pr.name, pr.release))
    offline = "--offline" in sys.argv
    check_versions(pr); check_facts(pr); check_links(pr); check_readme_txt(pr)
    check_pdf_infographic(pr); check_zip(pr); check_depot(pr); check_clutter(pr); check_git(pr, offline)
    print()
    for w in WARNINGS:
        print("warn: " + w)
    if ERRORS:
        print("%d things do not match:" % len(ERRORS))
        for e in ERRORS:
            print("  - " + e)
        raise SystemExit(1)
    print("Everything matches.")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args or args[0] not in ("build", "check"):
        raise SystemExit(__doc__)
    pr = Product(args[1] if len(args) > 1 else os.getcwd())
    (build if args[0] == "build" else check)(pr)


if __name__ == "__main__":
    main()
