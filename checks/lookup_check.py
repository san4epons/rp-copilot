"""Exercise the two real Windows entry controls and the speech submission boundary."""

import os
import runpy
import sys
import tempfile
import time
from pathlib import Path

package = Path(sys.argv[1]).resolve()
os.chdir(package)
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(package / "app"))
ui = runpy.run_path(str(package / "app/overlay.pyw"))
root = ui["tk"].Tk()
app = ui["Overlay"](root)
app.refresh_at = float("inf")


def wait_for(predicate, label):
    until = time.monotonic() + 5
    while time.monotonic() < until:
        root.update()
        if predicate():
            return
        time.sleep(0.015)
    raise AssertionError(
        f"{label}: {app.status.get()} / {app.body.get('1.0', 'end-1c')[:150]}"
    )


def send(text, method):
    app.entry.delete(0, "end")
    app.entry.insert(0, text)
    if method == "enter":
        app.entry.focus_force()
        root.update()
        app.entry.event_generate("<Return>")
    else:
        button = next(
            w for w in app.entry.master.winfo_children() if w.winfo_class() == "Button"
        )
        button.invoke()
    root.update()


def source_is(key):
    return bool(app.links and key in app.links[0][0] and app.links[0][1])


try:
    root.update()
    send("облачный кофейник", "button")
    wait_for(
        lambda: "не наш" in app.body.get("1.0", "end-1c").lower(),
        "first manual miss in the answer area",
    )
    send("Чем занимается ФСО?", "button")
    wait_for(
        lambda: source_is("12.1") and "охран" in app.body.get("1.0", "end").lower(),
        "typed control",
    )
    print("Button: exact FSO answer and source", flush=True)
    send("ПГО п. 1.2", "enter")
    wait_for(lambda: source_is("ПГО · п. 1.2"), "typed reference via Enter")
    print("Enter: document reference answered", flush=True)
    send("Какие ветви власти есть на проекте?", "button")
    wait_for(lambda: source_is("Конституция РО · ст. 10"), "typed paraphrase")
    previous = app.body.get("1.0", "end-1c")
    send("марсианский огород", "enter")
    wait_for(
        lambda: (
            "не наш" in app.status.get().lower()
            and app.body.get("1.0", "end-1c") == previous
        ),
        "manual miss with pinned answer",
    )
    from question_history import default_directory, history_rows

    assert any(
        "марсианский огород" in row["question"] and row["status"] == "missing"
        for row in history_rows(default_directory())
    )
    from threading import Event

    app.stopped = Event()
    app.handle(
        "heard",
        dict(turn=1, text="Вижу сотрудников ФСО, а чем они занимаются?", delay=0),
    )
    wait_for(lambda: source_is("ПГО · п. 12.1"), "voice with organization in lead-in")
    old = app.replies.turn
    app.handle("heard", dict(turn=2, text="понятно я просто говорю дальше", delay=0))
    assert app.replies.turn == old
    print("Paraphrase, visible miss, journal, voice and chatter: OK", flush=True)
finally:
    app.close()
