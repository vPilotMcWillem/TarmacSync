# -*- coding: utf-8 -*-
"""Testgroep WEBPAGINAS, de pagina's zelf: hun script uitgevoerd in een nagemaakte browser (Node, zonder X-Plane)."""
import json
import os
import shutil
import subprocess

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.environ["SPEC_SYNC"], "plugin", "TarmacSync", "TarmacSync_web")
NODE = shutil.which("node")

START = r"""
const { world, settle } = require(process.argv[1]);
const fs = require('fs'), web = process.argv[2];
function page(name, o) {
  o = o || {};
  const w = world(Object.assign({ route: (url) => url.includes('state.json') ? w.state : null }, o));
  w.state = o.state === undefined ? {} : o.state;
  const html = fs.readFileSync(web + '/' + name, 'utf8');
  const add = (tag, id) => w.add(tag, { id, clientWidth: 1600, clientHeight: 170 });
  for (const m of html.matchAll(/<(\w+)[^>]*?\sid="([\w-]+)"/g)) add(m[1], m[2]);
  const made = w.document.createElement;
  w.document.createElement = (t) => t === 'canvas' ? { getContext: () => ({ measureText: (s) => ({ width: String(s).length * 7 }) }) } : made(t);
  const box = w.document.getElementById('map');
  if (box) { w.add('canvas', { getContext: () => ({}) }, box); w.add('div', { className: 'zoom', offsetLeft: 1400, offsetTop: 34, offsetWidth: 52, offsetHeight: 112 }, box); }
  if (o.obs) w.window.obsstudio = {};
  if (html.includes('src="common.js"')) w.run(fs.readFileSync(web + '/common.js', 'utf8'));
  for (const m of html.matchAll(/<script>([\s\S]*?)<\/script>/g)) w.run(m[1]);
  w.el = (id) => w.document.getElementById(id);
  w.tick = async () => { for (const [f] of w.intervals) await f(); await settle(); };
  return w;
}
const now = () => Date.now() / 1000;
const plan = { origin: 'EKCH', destination: 'EHAM', dep_gate: 'B4', arr_gate: '12', aircraft: 'A320', callsign: 'KLM1125', total_nm: 340 };
const taxi = { kind: 'departure', icao: 'EHAM', total_m: 1700, progress_m: 100, start: { label: 'C8', sub: 'STAND' },
  end: { label: 'RWY 24', sub: 'HOLD A3' }, segments: [{ name: 'A', from_m: 0, to_m: 1700 }] };
(async () => {
BODY
})().then((r) => process.stdout.write(JSON.stringify(r))).catch((e) => { process.stderr.write(String(e.stack)); process.exit(1); });
"""


def run(body):
    if not NODE:
        pytest.skip("Node.js is niet geinstalleerd")
    got = subprocess.run([NODE, "-e", START.replace("BODY", body), os.path.join(HERE, "fakedom.js"), WEB],
                         capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert got.returncode == 0, got.stderr
    return json.loads(got.stdout)


def test_bar_page_shows_the_flight_bar_when_x_plane_does():
    got = run("""const w = page('bar.html', { state: { show: 'flight' } }); await settle();
const look = () => [w.el('taxi').style.visibility, w.el('flight').style.visibility];
const a = look(); w.state = { show: 'taxi' }; await w.tick();
return [a, look()];""")
    assert got == [["hidden", "visible"], ["visible", "hidden"]]


def test_bar_page_stands_at_the_top_100_pixels_down():
    got = run("""const a = page('bar.html'), b = page('bar.html', { search: '?pos=bottom&y=20' }); await settle();
return [a.el('taxi').src, a.el('flight').src, b.el('taxi').src];""")
    assert got == ["/taxi?pos=top&y=100", "/flight?pos=top&y=100", "/taxi?pos=bottom&y=20"]


def test_in_obs_the_page_has_no_logo_and_asks_no_map():
    got = run("""const asked = async (o) => { const w = page('bar.html', o); w.run(fs.readFileSync(web + '/barmap.js', 'utf8')); await settle();
  return [w.log.fetched.some((u) => u.includes('map.json')), w.document.documentElement.classList.contains('obs')]; };
return [await asked({ obs: true }), await asked({ obs: true, search: '?map=1' }), await asked({})];""")
    assert got == [[False, True], [True, True], [True, False]]


def test_pages_ask_again_every_second():
    got = run("""const w = page('route.html', { state: {} }); await settle();
const n = w.log.fetched.length; await w.tick();
return [w.intervals.map((i) => i[1]), w.log.fetched.length - n];""")
    assert got == [[1000], 1]


def test_values_older_than_three_seconds_are_not_shown():
    got = run("""const state = (age) => ({ plan, live: { t: now() - age, gs_kt: 250, alt_ft: 12000 } });
const w = page('flight.html', { state: state(1) }); await settle();
const a = [w.el('gs').textContent, w.el('alt').textContent];
w.state = state(5); await w.tick();
return [a, [w.el('gs').textContent, w.el('alt').textContent]];""")
    assert got == [["250 kt", "12000 ft"], ["—", "—"]]


def test_taxi_bar_page_only_with_a_route():
    got = run("""const w = page('route.html', { state: { taxi: { waiting: 'Choose a runway' } } }); await settle();
const a = w.el('bar').classList.contains('show'); w.state = { taxi }; await w.tick();
return [a, w.el('bar').classList.contains('show'), w.el('svg').innerHTML];""")
    assert got[0] is False and got[1] is True and "TAXI OUT - EHAM" in got[2] and "RWY 24" in got[2]


def test_taxi_bar_page_is_92_percent_and_170_pixels_high():
    got = run("""const w = page('route.html', { state: { taxi } }), h = page('route.html', { state: { taxi }, search: '?h=200' }); await settle();
return [w.el('svg').innerHTML, w.el('bar').style.height, h.el('bar').style.height];""")
    assert 'fill-opacity=".92"' in got[0] and got[1:] == ["170px", "200px"]


def test_flight_bar_page_only_with_a_flight_plan():
    got = run("""const w = page('flight.html', { state: {} }); await settle();
const a = w.el('bar').classList.contains('show'); w.state = { plan }; await w.tick();
return [a, w.el('bar').classList.contains('show'), w.el('dep').textContent, w.el('arr').textContent, w.el('ag').textContent];""")
    assert got == [False, True, "EKCH", "EHAM", "12"]


def test_plus_and_minus_zoom_the_map_on_the_page(tmp_path, monkeypatch):
    """De kaart van de echte plugin (/map.json), getekend door barmap.js."""
    import test_webmap
    p, _x = test_webmap.rig(tmp_path, monkeypatch)
    answer = tmp_path / "map.json"
    answer.write_text(json.dumps(test_webmap.ready(p)), encoding="utf-8")
    got = run("""const data = JSON.parse(fs.readFileSync(%s, 'utf8'));
const w = page('bar.html', { route: (url) => url.includes('map.json') ? data : {} });
let scale = 0, clock = 5000;
const ctx = new Proxy({}, { get: (t, k) => k in t ? t[k] : (...a) => { if (k === 'transform') scale = Math.hypot(a[0], a[1]); return { width: 10 }; },
  set: (t, k, v) => { t[k] = v; return true; } });
const canvas = w.el('map').querySelector('canvas');
Object.assign(canvas, { clientWidth: 1500, clientHeight: 700, getContext: () => ctx });
w.run(fs.readFileSync(web + '/barmap.js', 'utf8')); await settle();
const draw = () => { for (const f of w.log.frames.splice(0)) f(w.context.performance.now() + (clock += 5000)); return scale; };
const a = draw(); await w.el('in').fire('click'); const b = draw(); await w.el('out').fire('click'); await w.el('out').fire('click');
return [a, b, draw()];""" % json.dumps(str(answer)))
    first, closer, further = got
    assert closer > first > 0 and further < first
