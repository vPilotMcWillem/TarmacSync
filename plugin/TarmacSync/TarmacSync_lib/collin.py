# -*- coding: utf-8 -*-
"""The voice Collin_Speak, rendered live and offline by the engine in the package's own folder 'voice'.
The same file in TarmacPilot and TarmacSync.

say(text) only queues and can be called at any moment; one thread renders; tick(), called from X-Plane's flight loop, does
every xp call and plays.  Both plug-ins share one 'busy until', so they never talk through each other."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unicodedata
import wave
from collections import OrderedDict, deque

HERE = os.path.dirname(os.path.abspath(__file__))
VOICE = os.path.join(os.path.dirname(HERE) if HERE.endswith("_lib") else HERE, "voice")
MODEL = (("pocket-lm-flow", "lm_flow.int8.onnx"), ("pocket-lm-main", "lm_main.int8.onnx"),
         ("pocket-encoder", "encoder.onnx"), ("pocket-decoder", "decoder.int8.onnx"),
         ("pocket-text-conditioner", "text_conditioner.onnx"), ("pocket-vocab-json", "vocab.json"),
         ("pocket-token-scores-json", "token_scores.json"))
REFERENCE = "collin_speak.wav"
RATE = 24000
TIMEOUT_S = 15.0
STALE_S = 8.0               # a sentence that waited longer is old news (not a priority one)
QUEUE_MAX = 12
CACHE_MAX = 40
GAP_S = 0.15                # a breath between two sentences
URGENT_S = 1.5              # a priority sentence of the other plug-in counts this long after its last tick
FAILS_MAX = 3               # so many failures in a row: silent from then on
BUS = "_tarmac_collin_bus"
DIGITS = "zero one two three four five six seven eight nine".split()
SIDES = {"L": "left", "R": "right", "C": "center"}
LETTERS = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", (
    "Alpha Bravo Charlie Delta Echo Foxtrot Golf Hotel India Juliett Kilo Lima Mike November Oscar Papa Quebec Romeo "
    "Sierra Tango Uniform Victor Whiskey X-ray Yankee Zulu").split()))


def _spell(code):
    return " ".join(LETTERS.get(c) or DIGITS[int(c)] for c in code)


def normalise(text):
    """Only what the engine would misread: codes still written as letters and digits.  Plain ASCII, ends as a sentence."""
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode("ascii")
    text = " ".join(text.split())
    text = re.sub(r"\b([0-3]?\d)([LRC])\b", lambda m: _spell(m[1]) + " " + SIDES[m[2]], text)
    text = re.sub(r"\b([Rr]unway )(\d{1,2})\b", lambda m: m[1] + _spell(m[2]), text)
    text = re.sub(r"\b([A-Z]{1,2})(\d{1,3})\b", lambda m: _spell(m[1] + m[2]), text)
    if text and text[-1] not in ".!?":
        text += "."
    return text


def windows():
    return os.name == "nt"


def engine_path(voice):
    """The engine for this computer, or None."""
    if windows():
        return os.path.join(voice, "win", "sherpa-onnx-offline-tts.exe")
    if sys.platform == "darwin":
        return os.path.join(voice, "mac", "sherpa-onnx-offline-tts")
    return None


def _bus():
    """What both plug-ins share (one Python): looked up every time, so that a reload of either one does no harm."""
    bus = sys.modules.get(BUS)
    if bus is None:
        new = types.ModuleType(BUS)
        new.busy_until, new.owner, new.urgent = 0.0, None, {}
        new.channel, new.cut = None, False          # what sounds now; cut: it is a stop/brake sentence itself
        bus = sys.modules.setdefault(BUS, new)
    return bus


class _Item:
    def __init__(self, text, priority, born, pcm, cut):
        self.text, self.priority, self.born, self.pcm, self.cut = text, priority, born, pcm, cut

    def rank(self):
        return 2 if self.cut else 1 if self.priority else 0


class Collin:
    def __init__(self, log, voice=None):
        self.log, self.voice = log, voice or VOICE
        self.cond = threading.Condition()           # guards items and cache; never held while rendering
        self.proc_lock = threading.Lock()
        self.items = deque()                        # in the order they are to be heard, priority ones first
        self.cache = OrderedDict()
        self.always, self.kept = [], {}             # urgent sentences rendered ahead: never pushed out of memory
        self.note, self.noted = "", False           # one sentence that failed (the voice goes on)
        self.thread = self.halt = self.proc = None
        self.dead = False
        self.reason, self.told, self.fails = "", False, 0
        self.playing = None                         # (buffer, channel, ends at): the buffer lives while it plays

    # ---- any thread: no xp, no files, never waits
    def start(self):
        if self.thread is None and not self.dead:
            self.halt = threading.Event()
            self.thread = threading.Thread(target=self._run, args=(self.halt,), name="Collin-voice", daemon=True)
            self.thread.start()

    def preload(self, texts):
        """Render these when there is nothing else to do, and keep them: they are then heard at once."""
        with self.cond:
            self.always = [t for t in map(normalise, texts) if t]
            self.cond.notify_all()
        self.start()

    def say(self, text, priority=False, cut=False):
        """cut: stop / brake.  It goes first and ends a sentence that is playing and is not one itself."""
        text = normalise(text)
        if self.dead or not text:
            return
        with self.cond:
            pcm = self.kept.get(text) or self.cache.get(text)
            if text in self.cache:
                self.cache.move_to_end(text)
            item = _Item(text, priority or cut, time.monotonic(), pcm, cut)
            at = next((i for i, other in enumerate(self.items) if other.rank() < item.rank()), len(self.items))
            self.items.insert(at, item)
            if len(self.items) > QUEUE_MAX:         # full: the oldest ordinary one goes
                self.items.remove(next((o for o in self.items if not o.priority), self.items[0]))
            self.cond.notify_all()
        self.start()

    # ---- X-Plane's main thread
    def tick(self):
        if self.note and not self.noted:
            self.noted = True
            self.log("a sentence was not spoken: " + self.note)
        if self.reason and not self.told:
            self.told = True
            self.log("no voice: " + self.reason)
        bus, now, me = _bus(), time.monotonic(), id(self)
        with self.cond:
            for item in [i for i in self.items if not i.priority and now - i.born > STALE_S]:
                self.items.remove(item)
            if self.items and self.items[0].priority:
                bus.urgent[me] = now
            else:
                bus.urgent.pop(me, None)
            if self.playing and (now >= self.playing[2] or bus.owner != me):
                self.playing = None                 # ended, or cut off by a stop / brake sentence of the other one
            if not self.items or self.items[0].pcm is None:
                return
            cutting = self.items[0].cut and now < bus.busy_until and not bus.cut
            if not cutting and (self.playing or now < bus.busy_until):
                return
            if not self.items[0].priority and any(k != me and now - t < URGENT_S for k, t in bus.urgent.items()):
                return
            item = self.items.popleft()
            pcm = item.pcm
            if not (self.items and self.items[0].priority):
                bus.urgent.pop(me, None)
        try:
            import xp
            if cutting:
                self._silence(bus)
                self.playing = None
            channel = xp.playPCMOnBus(pcm, len(pcm), getattr(xp, "FMOD_SOUND_FORMAT_PCM16", 2), RATE, 1, 0, xp.AudioUI)
        except Exception as exc:                    # noqa - no sound: everything else goes on
            self._fail("X-Plane did not play it: %r" % (exc,), fatal=True)
            return
        ends = now + len(pcm) / (2.0 * RATE) + GAP_S
        self.playing = (pcm, channel, ends)
        bus.busy_until, bus.owner, bus.channel, bus.cut = ends, me, channel, item.cut

    def _silence(self, bus):
        """Stop what sounds now."""
        if bus.channel is not None:
            try:
                import xp
                xp.stopAudio(bus.channel)
            except Exception:                       # noqa
                pass
        bus.busy_until, bus.channel, bus.cut = 0.0, None, False

    def hush(self):
        """The voice is switched off: nothing that waits is said and our own sentence stops.  say() works as before."""
        with self.cond:
            self.items.clear()
        bus, me = _bus(), id(self)
        bus.urgent.pop(me, None)
        playing, self.playing = self.playing, None
        if playing and bus.owner == me and time.monotonic() < playing[2]:
            self._silence(bus)

    def stop(self):
        """Ends the thread, the engine and the sound.  say() afterwards starts again."""
        thread, self.thread = self.thread, None
        with self.cond:
            if self.halt is not None:
                self.halt.set()
            self.items.clear()
            self.cond.notify_all()
        with self.proc_lock:
            if self.proc is not None:
                try:
                    self.proc.kill()
                except OSError:
                    pass
        if thread is not None:
            thread.join(2.0)                        # the engine is killed: this is at once
        self.hush()

    # ---- the render thread
    def _fail(self, reason, fatal=False):
        self.fails += 1
        if not fatal and self.fails < FAILS_MAX:
            self.note = self.note or reason
        else:
            self.reason = self.reason or reason
            with self.cond:
                self.dead = True
                self.items.clear()

    def _missing(self):
        exe = engine_path(self.voice)
        if exe is None:
            return "no engine for this system"
        need = [exe, os.path.join(self.voice, REFERENCE)]
        need += [os.path.join(self.voice, "model", name) for _, name in MODEL]
        for path in need:
            if not os.path.isfile(path):
                return "missing file voice/" + os.path.relpath(path, self.voice).replace(os.sep, "/")
        if not windows() and not os.access(exe, os.X_OK):
            os.chmod(exe, os.stat(exe).st_mode | 0o755)     # unzipping can lose it
        return ""

    def _workdir(self):
        folder = tempfile.mkdtemp(prefix="collin-")
        if windows() and not folder.isascii():      # the engine gets no such path: inside 'voice', given relatively
            shutil.rmtree(folder, ignore_errors=True)
            folder = tempfile.mkdtemp(prefix="tmp-collin-", dir=self.voice)
        return folder

    def _run(self, halt):
        folder = None
        try:
            reason = self._missing()
            if reason:
                self._fail(reason, fatal=True)
                return
            folder = self._workdir()
            while not halt.is_set():
                with self.cond:
                    item = next((i for i in self.items if i.pcm is None), None)
                    text = item.text if item else next((t for t in self.always if t not in self.kept), None)
                    if text is None:
                        if not halt.is_set():
                            self.cond.wait()
                        continue
                    pcm = self.kept.get(text) or self.cache.get(text)
                if pcm is None:
                    pcm = self._render(text, folder, halt)
                with self.cond:
                    if halt.is_set():
                        break
                    if pcm is None:
                        if item in self.items:
                            self.items.remove(item)
                        elif item is None and text in self.always:
                            self.always.remove(text)        # not tried over and over
                        continue
                    if text in self.always:
                        self.kept[text] = pcm
                    else:
                        self.cache[text] = pcm
                    if item:
                        item.pcm = pcm
                    while len(self.cache) > CACHE_MAX:
                        self.cache.popitem(last=False)
        except Exception as exc:                    # noqa - without a voice everything else goes on
            self._fail(repr(exc), fatal=True)
        finally:
            if folder:
                shutil.rmtree(folder, ignore_errors=True)

    def command(self, text, out):
        """The engine's argument list.  Never a shell; a text is never taken for an option."""
        args = [engine_path(self.voice)]
        args += ["--%s=%s" % (option, os.path.join("model", name)) for option, name in MODEL]
        args += ["--reference-audio=" + REFERENCE, "--num-threads=2", "--output-filename=" + out]
        return args + [" " + text if text.startswith("-") else text]

    def _render(self, text, folder, halt):
        wav = os.path.join(folder, "say.wav")
        out = os.path.relpath(wav, self.voice) if folder.startswith(self.voice + os.sep) else wav
        flags = 0x08000000 | 0x00004000 if windows() else 0     # no window, below normal priority
        try:
            with self.proc_lock:
                if halt.is_set():
                    return None
                proc = self.proc = subprocess.Popen(
                    self.command(text, out), cwd=self.voice, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE, creationflags=flags)
        except OSError as exc:
            self._fail("the engine does not start: %s" % exc, fatal=True)
            return None
        try:
            try:
                _, err = proc.communicate(timeout=TIMEOUT_S)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
                self._fail("the engine took longer than %d s" % TIMEOUT_S)
                return None
            if halt.is_set():
                return None
            if proc.returncode != 0:
                last = (err or b"").decode("utf-8", "replace").strip().splitlines()[-1:]
                self._fail("the engine ended with code %s %s" % (proc.returncode, "".join(last)[:200]))
                return None
            with wave.open(wav, "rb") as f:
                if (f.getnchannels(), f.getsampwidth(), f.getframerate()) != (1, 2, RATE):
                    self._fail("the engine wrote another sound format", fatal=True)
                    return None
                pcm = f.readframes(f.getnframes())
            os.remove(wav)
            self.fails = 0
            return pcm
        except (OSError, EOFError, wave.Error) as exc:
            self._fail("no sound from the engine: %r" % (exc,))
            return None
        finally:
            with self.proc_lock:
                self.proc = None
