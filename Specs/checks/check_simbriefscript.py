# -*- coding: utf-8 -*-
"""Testgroep SIMBRIEF-SCRIPT: de echte functies uit TarmacSync.user.js, uitgevoerd met Node (zonder browser of internet)."""
import json
import os
import shutil
import subprocess

import pytest

SCRIPT = os.path.join(os.environ["SPEC_SYNC"], "TarmacSync.user.js")
NODE = shutil.which("node")

# haalt een functie uit het script: de kortste tekst vanaf "function naam(" die als code klopt
TAKE = r"""
const src = require('fs').readFileSync(process.argv[1], 'utf8');
function take(name) {
  const m = new RegExp('(async )?function ' + name + '\\(').exec(src);
  if (!m) throw new Error('geen functie ' + name);
  for (let i = src.indexOf('}', m.index); i > 0; i = src.indexOf('}', i + 1)) {
    const part = src.slice(m.index, i + 1);
    try { new Function('return (' + part + ')'); return part; } catch (e) { }
  }
  throw new Error('niet te lezen: ' + name);
}
const config = new Function('return ' + /const CONFIG = (\{[\s\S]*?\n  \});/.exec(src)[1])();
"""


def run(names, body):
    """Voer body uit met deze functies van het script; geeft wat body teruggeeft."""
    if not NODE:
        pytest.skip("Node.js is niet geinstalleerd")
    code = TAKE + """
const env = 'const CONFIG = config; const console = {log(){}, warn(){}, error(){}};\\n' + %s.map(take).join('\\n');
new Function('config', 'return (async () => {\\n' + env + '\\n%s })();')(config).then((r) => process.stdout.write(JSON.stringify(r)));
""" % (json.dumps(names), body.replace("\\", "\\\\").replace("'", "\\'").replace("\n", " "))
    got = subprocess.run([NODE, "-e", code, SCRIPT], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert got.returncode == 0, got.stderr
    return json.loads(got.stdout)


def test_own_number_from_year_day_and_month():
    assert run(["sbrfNumber"], 'return [sbrfNumber(new Date(2026, 0, 5)), sbrfNumber(new Date(2026, 11, 25)), sbrfNumber(null)];') == ["605A", "625L", None]


def test_reverse_direction_gets_one_more():
    assert run(["flipParity"], 'return flipParity("1009");') == "1010"


def test_flight_code_is_split_in_airline_and_number():
    got = run(["splitAirlineAndNumber"], 'return ["KL1009", "KLM77", "U2 8001"].map(splitAirlineAndNumber);')
    assert got == [{"airline": "KL", "number": "1009"}, {"airline": "KLM", "number": "77"}, {"airline": "U2", "number": "8001"}]


CASCADE = """
const readKey = (k) => ({depart: "EHAM", arrive: "EKCH", date: "2026-01-05", deph: "10", depm: "30"})[k] || "";
const getPreferredAirline = () => "";
const asked = [];
const queryDirection = async (a, b) => { asked.push(a + "-" + b); return ANSWERS[asked.length - 1]; };
const r = await resolve("x");
return [r, asked];
"""
NAMES = ["resolve", "toMinutes", "parseDate", "getDeparturMinutesFromSplitFields", "weekdayCode", "flipParity", "sbrfNumber"]


@pytest.mark.parametrize("answers,value,source,asked", [
    ('[{ok: true, number: "1009", airline: "KL"}]', "1009", "airlabs", 1),
    ('[{ok: false}, {ok: true, number: "1009", airline: "KL"}]', "1010", "reverse", 2),
    ('[{ok: false}, {ok: false}]', "605A", "sbrf", 2)])
def test_order_real_flight_then_reverse_then_own_number(answers, value, source, asked):
    r, log = run(NAMES, CASCADE.replace("ANSWERS", answers))
    assert (r["value"], r["source"], len(log)) == (value, source, asked) and log[0] == "EHAM-EKCH"


PICK = """
const getEndpointMode = () => "schedules";
let shown = 0;
const showFlightPicker = async (rows) => { shown += 1; return CHOICE; };
const rows = [{flight_iata: "KL1", airline_iata: "KL", dep_time_utc: "08:00"}, {flight_iata: "KL3", airline_iata: "KL", dep_time_utc: "23:50"},
              {flight_iata: "SK5", airline_iata: "SK", dep_time_utc: "00:10"}];
const r = await pickFlight(rows, AIRLINE, 5, null);
return [r && r.flight_iata || r, shown];
"""


@pytest.mark.parametrize("choice,airline,expected", [("rows[0]", "''", "KL1"), ('"AUTO"', "''", "SK5"), ('"AUTO"', '"KL"', "KL3"),
                                                     ('"CANCEL"', "''", "CANCEL")])
def test_more_flights_you_choose_or_the_nearest_time(choice, airline, expected):
    body = PICK.replace("CHOICE", choice).replace("AIRLINE", airline.replace("''", '""'))
    assert run(["pickFlight", "toMinutes", "circDiff"], body) == [expected, 1]


def test_key_is_taken_out_of_a_file_line():
    got = run(["extractApiKeyFromText"], 'return [extractApiKeyFromText("api_key = abc123"), extractApiKeyFromText(" abc \\nx")];')
    assert got == ["abc123", "abc"]
