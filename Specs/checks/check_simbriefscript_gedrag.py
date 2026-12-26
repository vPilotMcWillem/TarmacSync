# -*- coding: utf-8 -*-
"""Testgroep SIMBRIEF-SCRIPT, het hele script: in een nagemaakte browser geladen, knoppen aangeklikt (Node, zonder internet)."""
import json
import os
import shutil
import subprocess

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.environ["SPEC_SYNC"], "TarmacSync.user.js")
NODE = shutil.which("node")

START = r"""
const { world, settle } = require(process.argv[1]);
const src = require('fs').readFileSync(process.argv[2], 'utf8');
function simbrief(o) {
  o = o || {};
  const w = world(o);
  const field = (tag, name, value) => w.add(tag, { name, _value: value || '' });
  w.f = { orig: field('input', 'orig', 'EHAM'), dest: field('input', 'dest', 'EKCH'), date: field('input', 'date', '05 Jan 2026 - 10:30'),
    airline: field('input', 'airline'), fltnum: field('input', 'fltnum'), origgate: field('input', 'origgate'), destgate: field('input', 'destgate', o.typedGate),
    remarks: w.add('textarea', { id: 'manualrmk' }) };
  if (o.before) o.before(w);
  w.run(src);
  w.byId = (id) => w.document.getElementById(id);
  w.label = (id) => w.byId(id).querySelector('.tsync-label').textContent;
  w.search = async () => { await w.byId('tsync-btn').click(); await settle(); };
  return w;
}
const KEY = 'geheim123';
const flight = (more) => Object.assign({ flight_iata: 'KL1125', airline_iata: 'KL', airline_icao: 'KLM', dep_time_utc: '10:35', arr_time_utc: '12:00' }, more);
const airlabs = (rows, osm) => (url) => url.includes('airlabs.co') ? { response: rows } : url.includes('overpass') ? (osm || { elements: [] }) : null;
(async () => {
BODY
})().then((r) => process.stdout.write(JSON.stringify(r))).catch((e) => { process.stderr.write(String(e.stack)); process.exit(1); });
"""


def run(body):
    if not NODE:
        pytest.skip("Node.js is niet geinstalleerd")
    got = subprocess.run([NODE, "-e", START.replace("BODY", body), os.path.join(HERE, "fakedom.js"), SCRIPT],
                         capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert got.returncode == 0, got.stderr
    return json.loads(got.stdout)


def test_toolbar_has_real_flights_debug_mode_airline_and_load_key():
    got = run("""const w = simbrief();
return [w.label('tsync-btn'), w.label('tsync-debug-btn'), w.byId('tsync-mode-btn').querySelector('.tsync-value').textContent,
        !!w.byId('tsync-airline-pref'), w.label('tsync-key-btn')];""")
    assert got == ["Real Flights", "Debug", "Schedules", True, "Load key"]


def test_one_click_fills_flight_airline_gates_terminal_baggage_and_status():
    got = run("""const w = simbrief({ storage: { sbrf_airlabs_api_key: KEY },
  route: airlabs([flight({ dep_gate: 'D7', arr_gate: 'A12', dep_terminal: '2', arr_terminal: '3', arr_baggage: '9', status: 'scheduled' })]) });
await w.search();
return [w.f.fltnum.value, w.f.airline.value, w.f.origgate.value, w.f.destgate.value, w.f.remarks.value, w.log.fetched, w.label('tsync-btn')];""")
    number, airline, dep, arr, remarks, fetched, label = got
    assert (number, airline, dep, arr) == ("1125", "KL", "D7", "A12")
    for part in ("Status: scheduled", "DepTerm: 2", "ArrTerm: 3", "Baggage: 9", "ARRIVAL_STAND=A12;"):
        assert part in remarks
    assert fetched[0].startswith("https://airlabs.co/api/v9/schedules?") and "dep_icao=EHAM" in fetched[0]
    assert label.endswith("1125")


def test_mode_switches_between_schedules_and_routes():
    got = run("""const w = simbrief({ storage: { sbrf_airlabs_api_key: KEY }, route: airlabs([flight()]) });
await w.byId('tsync-mode-btn').click();
const name = w.byId('tsync-mode-btn').querySelector('.tsync-value').textContent;
await w.search();
return [name, w.log.fetched[0]];""")
    assert got[0] == "Routes" and got[1].startswith("https://airlabs.co/api/v9/routes?")


def test_cancel_in_the_flight_list_fills_in_nothing():
    got = run("""const w = simbrief({ storage: { sbrf_airlabs_api_key: KEY }, route: airlabs([flight(), flight({ flight_iata: 'KL1127' })]) });
const done = w.byId('tsync-btn').click(); await settle();
const cancel = [...w.document.body.all()].find((e) => e.textContent === 'Cancel (fill in nothing)').parentElement;
await cancel.click(); await done; await settle();
return [w.f.fltnum.value, w.f.airline.value, w.f.remarks.value];""")
    assert got == ["", "", ""]


def test_airline_field_keeps_that_airline_and_shows_others_when_it_does_not_fly():
    got = run("""const rows = [flight(), flight({ flight_iata: 'SK550', airline_iata: 'SK', airline_icao: 'SAS', dep_time_utc: '10:31' })];
const out = [];
for (const code of ['KLM', 'BA']) {
  const w = simbrief({ storage: { sbrf_airlabs_api_key: KEY }, route: airlabs(rows) });
  w.byId('tsync-airline-pref').value = code; await w.byId('tsync-airline-pref').fire('input');
  const done = w.byId('tsync-btn').click(); await settle();
  const auto = [...w.document.body.all()].find((e) => e.textContent === 'Choose automatically');
  if (auto) { await auto.parentElement.click(); }
  await done; await settle();
  out.push([w.f.fltnum.value, !!auto]);
}
return out;""")
    assert got == [["1125", False], ["550", True]]


def test_no_gate_asks_tarmacsync_in_x_plane_first_and_marks_it():
    got = run("""const w = simbrief({ storage: { sbrf_airlabs_api_key: KEY }, plugin: { stand: 'B17' }, route: airlabs([flight({ dep_gate: 'D7' })]) });
await w.search();
return [w.f.remarks.value, w.log.fetched.filter((u) => !u.includes('airlabs'))];""")
    remarks, fetched = got
    assert "ArrGate: B17" in remarks and "PICKED_GATES=ARR B17;" in remarks and "ARRIVAL_STAND=B17;" in remarks
    assert fetched and fetched[0].startswith("http://127.0.0.1:8737/stand.json?") and not any("overpass" in u for u in fetched)


def test_without_x_plane_the_gate_comes_from_openstreetmap():
    got = run("""const osm = { elements: [{ tags: { aeroway: 'gate', ref: 'C33' } }] };
const w = simbrief({ storage: { sbrf_airlabs_api_key: KEY }, plugin: null, route: airlabs([flight({ dep_gate: 'D7' })], osm) });
await w.search();
return [w.f.remarks.value, w.log.fetched];""")
    assert "PICKED_GATES=ARR C33;" in got[0] and "ARRIVAL_STAND=C33;" in got[0]
    assert any(u.startswith("https://overpass-api.de/") for u in got[1])


def test_a_typed_gate_is_kept_and_is_the_arrival_stand():
    got = run("""const w = simbrief({ storage: { sbrf_airlabs_api_key: KEY }, typedGate: 'E5', plugin: { stand: 'B17' }, route: airlabs([flight({ dep_gate: 'D7' })]) });
await w.search();
return [w.f.destgate.value, w.f.remarks.value];""")
    assert got[0] == "E5" and "ARRIVAL_STAND=E5;" in got[1] and "B17" not in got[1]


def test_the_key_stays_in_this_browser_and_is_not_in_the_debug_file():
    got = run("""const w = simbrief({ storage: { sbrf_airlabs_api_key: KEY }, plugin: { stand: 'B17' }, route: airlabs([flight()]) });
await w.search();
await w.byId('tsync-debug-btn').click();
return [w.log.blobs[w.log.blobs.length - 1], w.log.fetched, w.f.remarks.value, w.log.downloads];""")
    text, fetched, remarks, downloads = got
    assert "AirLabs call" in text and "***" in text and "geheim123" not in text and "geheim123" not in remarks
    assert all(u.startswith("https://airlabs.co/") for u in fetched if "geheim123" in u)
    assert downloads == ["debug.txt"]


def test_only_the_install_page_can_give_the_key():
    got = run("""const sent = [];
const w = simbrief({ opener: { postMessage: (m, o) => sent.push([m.type, o]) } });
const give = async (origin) => { for (const f of w.windowListeners.message) f({ origin, data: { type: 'tsync-key', key: 'abc999' } }); return w.context.localStorage.getItem('sbrf_airlabs_api_key'); };
return [await give('https://example.com'), await give('https://vpilotmcwillem.github.io'), sent];""")
    assert got[0] is None and got[1] == "abc999"
    assert all(origin == "https://vpilotmcwillem.github.io" for _type, origin in got[2]) and got[2][-1][0] == "tsync-key-saved"


def test_old_rfd_buttons_are_hidden_with_a_message():
    got = run("""const w = simbrief({ before: (w) => w.add('div', { id: 'sbrf-toolbar' }) });
const style = w.byId('tsync-rfd-off');
return [style && style.textContent, [...w.byId('tsync-rfd-note').all()].map((e) => e.textContent).join(' ')];""")
    assert got[0] == '[id^="sbrf-"]{display:none!important}' and "Remove the old version (RFD)" in got[1]
