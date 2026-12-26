# -*- coding: utf-8 -*-
"""The spoken call-outs of TarmacSync: only what matters now, each said once per flight, also when the plugins are
reloaded.  While TarmacPilot is there it says these itself and we are silent."""
from __future__ import annotations

import json
import os
import queue
import shutil
import subprocess
import threading

HOLD_CALL_M = 80.0                  # 'Holding point ... ahead' this far before the end of the departure route
ARRIVAL_CALL_NM = 80.0              # the arrival stand and runway are told this close to the destination, in the air
LETTERS = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", (
    "Alpha Bravo Charlie Delta Echo Foxtrot Golf Hotel India Juliett Kilo Lima Mike November Oscar Papa Quebec Romeo "
    "Sierra Tango Uniform Victor Whiskey X-ray Yankee Zulu").split()))
DIGITS = "zero one two three four five six seven eight nine".split()
SIDES = {"L": "left", "R": "right", "C": "center"}


def spell(name) -> str:
    """S7 -> 'Sierra seven'."""
    return " ".join(LETTERS.get(c) or DIGITS[int(c)] for c in str(name).upper() if c in LETTERS or c in "0123456789")


def runway(name) -> str:
    """26L -> 'two six left'."""
    name = str(name).upper()
    side = SIDES.get(name[-1:], "")
    return (spell(name[:-1]) + " " + side) if side else spell(name)


def wanted(taxi, arrival, flying, togo_nm):
    """What is worth saying at this moment: a list of (name to remember it by, the words)."""
    if flying:
        stand, rwy = arrival.get("stand"), arrival.get("rwy")
        if togo_nm is None or togo_nm > ARRIVAL_CALL_NM or not stand:
            return []
        words = "Arrival%s, stand %s" % (" runway " + runway(rwy) if rwy else "", spell(stand))
        return [("arrival %s %s" % (rwy or "", stand), words)]
    if not taxi or taxi.get("bare") or not taxi.get("segments") or taxi.get("kind") != "departure":
        return []
    end = taxi.get("end") or {}
    rwy = str(end.get("label") or "").removeprefix("RWY ").strip()
    if not rwy:
        return []
    out = [("route " + rwy, "Taxi route ready, runway " + runway(rwy))]
    left = float(taxi.get("total_m") or 0.0) - float(taxi.get("progress_m") or 0.0)
    if 0.0 <= left <= HOLD_CALL_M and float(taxi.get("progress_m") or 0.0) > 0.0:
        sub = str(end.get("sub") or "")
        hold = sub[5:].strip() if sub.startswith("HOLD ") else ""
        out.append(("hold %s %s" % (rwy, hold), "Holding point %s ahead" % spell(hold) if hold else "Holding point ahead"))
    return out


class Once:
    """Remembers what was said on this flight, in a small file, so that a reload of the plugins says nothing twice."""

    def __init__(self, path):
        self.path, self.flight, self.said = path, None, []

    def new(self, flight, name) -> bool:
        flight = "%d %s" % (os.getpid(), flight)    # another start of X-Plane is another flight
        if flight != self.flight:
            self.flight, self.said = flight, []
            try:
                with open(self.path, encoding="utf-8") as f:
                    kept = json.load(f)
                if kept["flight"] == flight:
                    self.said = [str(x) for x in kept["said"]]
            except (OSError, ValueError, KeyError, TypeError):
                pass
        if name in self.said:
            return False
        self.said.append(name)
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump({"flight": flight, "said": self.said}, f)
        except OSError:
            pass                                    # then only remembered until the next reload
        return True


class Voice:
    """An English voice: on Windows its own process with the user's voice (or an installed English one), on Mac and Linux
    X-Plane's own speech.  Starting and writing happen on a thread: X-Plane never waits."""
    PS = ("Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          "if($s.Voice.Culture.Name -notlike 'en*'){ $v=$s.GetInstalledVoices()|Where-Object{$_.Enabled -and "
          "$_.VoiceInfo.Culture.Name -like 'en*'}|Select-Object -First 1; if($v){ $s.SelectVoice($v.VoiceInfo.Name) } }; "
          "while(($l=[Console]::In.ReadLine()) -ne $null){ if($l.Trim()){ $s.Speak($l) } }")

    def __init__(self, speak_string):
        self.speak_string, self.lines, self.thread = speak_string, queue.Queue(), None

    def say(self, words):
        if os.name != "nt":
            self.speak_string(words)
            return
        if self.thread is None:
            self.thread = threading.Thread(target=self.run, name="TarmacSync-voice", daemon=True)
            self.thread.start()
        self.lines.put(words)

    def run(self):
        proc = None
        try:
            exe = shutil.which("pwsh") or shutil.which("powershell") or "powershell.exe"
            proc = subprocess.Popen([exe, "-NoProfile", "-NonInteractive", "-Command", self.PS], stdin=subprocess.PIPE,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)
            while True:
                words = self.lines.get()
                if words is None:
                    break
                proc.stdin.write((words + "\n").encode("ascii", "ignore"))
                proc.stdin.flush()
        except Exception as exc:                    # noqa - without a voice everything else goes on
            print("TarmacSync: no voice:", repr(exc))
        finally:
            if proc is not None:
                try:
                    proc.stdin.close()              # it finishes its sentence and ends
                except OSError:
                    pass

    def stop(self):
        if self.thread is not None:
            self.lines.put(None)
            self.thread = None
