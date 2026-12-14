"""Exercise the shipped Windows recognizers and Tk overlay using synthetic Russian speech."""

import audioop
import json
import os
import runpy
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

PACKAGE = Path(sys.argv[1]).resolve()
OUTPUT = Path(sys.argv[2]).resolve()
STRICT = "--require-live-text" in sys.argv
PIN_TEST = "--pin-and-review" in sys.argv
first_pinned = threading.Event()
OUTPUT.mkdir(parents=True, exist_ok=True)
os.chdir(PACKAGE)
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(PACKAGE / "app"))
import pyaudiowpatch as pa

ui = runpy.run_path(str(PACKAGE / "app/overlay.pyw"))
from win_audio import devices

try:
    print("Available WASAPI playback devices:", len(devices()), flush=True)
except (OSError, RuntimeError, LookupError) as error:
    print("WASAPI enumeration:", repr(error), flush=True)
fixtures = Path(__file__).resolve().parent / "fixtures"
pcm = []
for name in (["question", "preamble"] if PIN_TEST else ["question", "followup"]):
    with wave.open(str(fixtures / (name + ".wav")), "rb") as wav:
        raw = wav.readframes(wav.getnframes())
    chunks = [raw[i : i + 3200] for i in range(0, len(raw), 3200)]
    while chunks and audioop.rms(chunks[-1], 2) < 140:
        chunks.pop()
    stereo = audioop.tostereo(
        audioop.ratecv(b"".join(chunks), 2, 1, 16000, 48000, None)[0], 2, 1.0, 1.0
    )
    pcm.append(stereo + bytes(-len(stereo) % 19200))
device = {
    "name": "Test headphones",
    "index": 3,
    "maxInputChannels": 2,
    "defaultSampleRate": 48000,
}
marks = []
playback_done = threading.Event()


class Stream:
    def __init__(self, cb):
        self.cb = cb
        self.closed = threading.Event()

    def __enter__(self):
        threading.Thread(target=self.play, daemon=True).start()
        return self

    def __exit__(self, *args):
        self.closed.set()

    def is_active(self):
        return True

    def play(self):
        for index, clip in enumerate(pcm):
            marks.append({"start": time.monotonic()})
            for i in range(0, len(clip), 19200):
                if self.closed.wait(0.1):
                    return
                self.cb(clip[i : i + 19200], 4800, {}, 0)
            marks[-1]["end"] = time.monotonic()
            # Some playback endpoints deliver no more callbacks after the last sound.
            if PIN_TEST and index == 0:
                if not first_pinned.wait(20):
                    return
            elif self.closed.wait(12 if PIN_TEST else 2.65):
                return
        playback_done.set()


class Endpoint:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def get_loopback_device_info_generator(self):
        return iter([device])

    def get_default_wasapi_loopback(self):
        return device

    def open(self, **kwargs):
        return Stream(kwargs["stream_callback"])


pa.PyAudio = Endpoint
root = ui["tk"].Tk()
app = ui["Overlay"](root)
app.refresh_at = time.monotonic() + 999
events = []
handle = app.handle
def observe(kind, data):
    if kind in {"preview", "heard", "answer", "ai", "unmatched", "capture_error", "listening", "audio_notice"}:
        events.append((time.monotonic(), kind, data.get("text", data.get("answer", ""))[:180]))
    return handle(kind, data)
app.handle = observe
started = False
deadline = time.monotonic() + (55 if PIN_TEST else 32)
pinned_view = None
pin_result = None
answers = []
previews = []
last = ""
shown = ""
def sample_screen():
    global started, last, shown, pinned_view, pin_result
    if not started and app.device.get():
        app.toggle_audio()
        started = True
    stamp = time.monotonic()
    text = app.heard.get()
    answer = app.body.get("1.0", "end-1c")
    if text and text != last:
        previews.append((stamp, text))
        last = text
    if answer and answer != shown:
        answers.append((stamp, answer))
        shown = answer
    if PIN_TEST and app.latest_answer:
        latest = app.latest_answer[0]
        view = (app.question.get(), answer, tuple(app.links))
        if not first_pinned.is_set() and "четырёх звёзд" in latest.get("answer", "").lower():
            app.pin_button.invoke()
            if app.pinned:
                pinned_view = view
                first_pinned.set()
        elif first_pinned.is_set() and "преамбул" in latest.get("source", "").lower():
            unchanged = view == pinned_view and app.pinned
            app.pin_button.invoke()
            released = app.question.get(), app.body.get("1.0", "end-1c"), tuple(app.links)
            pin_result = unchanged, pinned_view, released, latest["text"]
            root.quit()
            return
    if stamp >= deadline or playback_done.is_set():
        root.quit()
    else:
        root.after(15, sample_screen)


# Exercise the same main loop as the desktop entry point. update() drains an
# arbitrary number of subsequent timer events before its caller can sample.
root.after(15, sample_screen)
root.mainloop()
if PIN_TEST:
    print("SPEECH_PIN_EVENTS", events, flush=True)
    print("SPEECH_PIN_RESULT", pin_result, flush=True)
    app.close()
    assert first_pinned.is_set() and pin_result, "Both recorded questions must reach their own answers"
    unchanged, first, released, transcript = pin_result
    assert unchanged and "программ" in first[0].lower() and first[2], first
    assert released[0] == transcript and "преамбул" in transcript.lower(), released
    assert released[1] and released[1] != first[1] and released[2] and released[2] != first[2], released
    for mark, word in zip(marks, ["программ", "преамбул"]):
        answered = next(t for t, kind, value in events if kind == "answer" and t >= mark["start"] and word in value.lower())
        print("PIN_ANSWER_MS", word, round((answered - mark["end"]) * 1000), flush=True)
    sys.exit(0)

results = []
for idx, mark in enumerate(marks):
    if "end" not in mark:
        continue
    upper = marks[idx + 1]["start"] if idx + 1 < len(marks) else time.monotonic()
    first = next(
        (
            (t - mark["start"]) * 1000
            for t, txt in previews
            if mark["start"] < t < mark["end"]
        ),
        None,
    )
    expected = ["четырёх звёзд", "генерального прокурора"][idx]
    delay = next(
        (
            (t - mark["end"]) * 1000
            for t, txt in answers
            if mark["end"] - 0.2 < t < upper and expected in txt.lower()
        ),
        None,
    )
    results.append(
        {
            "first_text_ms": round(first) if first is not None else None,
            "answer_after_speech_ms": round(delay) if delay is not None else None,
        }
    )
print("WINDOWS_VOICE", json.dumps(results), flush=True)
print(
    "TRANSCRIPTS",
    [(round(t - marks[0]["start"], 2), x) for t, x in previews] if marks else [],
    flush=True,
)
print("PLAYBACK", [(round(m["start"] - marks[0]["start"], 3), round(m["end"] - marks[0]["start"], 3)) for m in marks if "end" in m], flush=True)
if marks:
    print("EVENTS", [(round(t - marks[0]["start"], 3), k, text) for t, k, text in events], flush=True)
print("LAST_STATUS", app.status.get(), flush=True)
(OUTPUT / "timings.json").write_text(json.dumps(results), encoding="utf-8")
# Render an actual Tk window with its current transcript, answer and source link.
import ctypes
from ctypes import wintypes

user = ctypes.windll.user32
gdi = ctypes.windll.gdi32
hwnd = user.GetParent(root.winfo_id()) or root.winfo_id()
rect = wintypes.RECT()
user.GetWindowRect(hwnd, ctypes.byref(rect))
w, h = rect.right - rect.left, rect.bottom - rect.top
ptr = ctypes.c_void_p
user.GetWindowDC.argtypes = [ptr]
user.GetWindowDC.restype = ptr
gdi.CreateCompatibleDC.argtypes = [ptr]
gdi.CreateCompatibleDC.restype = ptr
gdi.CreateCompatibleBitmap.argtypes = [ptr, ctypes.c_int, ctypes.c_int]
gdi.CreateCompatibleBitmap.restype = ptr
gdi.SelectObject.argtypes = [ptr, ptr]
gdi.SelectObject.restype = ptr
user.PrintWindow.argtypes = [ptr, ptr, ctypes.c_uint]
gdi.GetDIBits.argtypes = [
    ptr,
    ptr,
    ctypes.c_uint,
    ctypes.c_uint,
    ptr,
    ptr,
    ctypes.c_uint,
]
gdi.DeleteObject.argtypes = [ptr]
gdi.DeleteDC.argtypes = [ptr]
user.ReleaseDC.argtypes = [ptr, ptr]
dc = user.GetWindowDC(hwnd)
mem = gdi.CreateCompatibleDC(dc)
bitmap = gdi.CreateCompatibleBitmap(dc, w, h)
old = gdi.SelectObject(mem, bitmap)
user.PrintWindow(hwnd, mem, 2)
gdi.SelectObject(mem, old)
import struct

header = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 32, 0, w * h * 4, 0, 0, 0, 0)
image = ctypes.create_string_buffer(w * h * 4)
if gdi.GetDIBits(mem, bitmap, 0, h, image, ctypes.create_string_buffer(header), 0):
    (OUTPUT / "overlay.bmp").write_bytes(
        b"BM" + struct.pack("<IHHI", 54 + len(image), 0, 0, 54) + header + image.raw
    )
gdi.DeleteObject(bitmap)
gdi.DeleteDC(mem)
user.ReleaseDC(hwnd, dc)
app.close()
assert started and len(results) == 2, results
if STRICT:
    assert all(
        r["first_text_ms"] is not None
        and r["answer_after_speech_ms"] is not None
        and r["answer_after_speech_ms"] < 2200
        for r in results
    ), results

if STRICT:
    import subprocess

    helper = PACKAGE / "whisper/rp-whisper.exe"
    with wave.open(str(fixtures / "question.wav"), "rb") as wav:
        sample = wav.readframes(wav.getnframes())
    packet = struct.pack("<I", len(sample)) + sample
    output = subprocess.run(
        [str(helper), "models/ggml-small-q5_1.bin"],
        input=packet * 2,
        capture_output=True,
        timeout=40,
        check=False,
    )
    lines = output.stdout.decode("utf-8", "replace").splitlines()
    print("Whisper reused for two phrases:", lines, flush=True)
    assert (
        output.returncode == 0
        and len(lines) == 2
        and all("программ" in t.lower() for t in lines)
    ), (output.returncode, output.stderr[-1500:])

    # Launch by the same EXE the player double-clicks, from outside the application folder.
    subprocess.run(
        [str(PACKAGE / "RP Copilot.exe")], cwd=OUTPUT, timeout=10, check=True
    )
    user.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user.FindWindowW.restype = wintypes.HWND
    until = time.monotonic() + 12
    launched = None
    while time.monotonic() < until:
        launched = user.FindWindowW(None, "RP Copilot")
        if launched:
            break
        time.sleep(0.1)
    assert launched, "Windows launcher did not open the overlay"
    user.PostMessageW(wintypes.HWND(launched), 0x0010, 0, 0)
    print("RP Copilot.exe opened the overlay from the Cyrillic directory.", flush=True)
