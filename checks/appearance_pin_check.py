"""Exercise the shipped overlay's appearance controls without audio or network access."""

import json
import os
import runpy
import sys
import tempfile
from pathlib import Path
from threading import Event
from unittest.mock import patch


def check_pinning(app, row):
    # Deliver responses in a controlled order. Voice and typed questions still go
    # through the real worker, but its queued events cannot race these fixtures.
    app.win.after_cancel(app.tick_timer)
    app.stopped = Event()
    app.handle("answer", row)
    before = app.body.get("1.0", "end-1c")
    app.win.geometry("385x292")
    app.handle("preview", {"text": "длинная реплика на фоне " * 25, "turn": 1})
    app.win.update()
    assert app.question_label.cget("text") == row["text"]
    assert app.body.get("1.0", "end-1c") == before
    assert app.body.winfo_ismapped() and app.body.winfo_height() >= 40
    app.pin_button.invoke()
    app.details_button.invoke()
    expanded = app.body.get("1.0", "end-1c")
    assert row["text"] in expanded and row["full_answer"] in expanded
    assert app.links == [(row["source"], row["url"])]

    next_q = "Какие ветви власти есть на проекте?"
    turn = app.replies.turn
    app.handle("heard", {"text": next_q, "delay": 0, "turn": 2})
    assert app.replies.turn == turn + 1
    app.handle(
        "ai",
        {
            "text": next_q,
            "answer": "Другой ответ.",
            "details": "Подробное объяснение.",
            "source": "Ответ ИИ",
        },
    )
    app.handle("preview", {"text": "ещё одна реплика", "turn": 3})
    app.handle("unmatched", {"text": "другая тема", "answer": "Уточните вопрос."})
    assert app.question_label.cget("text") == row["text"]
    assert app.body.get("1.0", "end-1c") == expanded
    assert app.links == [(row["source"], row["url"])]
    app.pin_button.invoke()
    assert app.question_label.cget("text") == next_q
    assert next_q in app.body.get("1.0", "end-1c")
    assert "Подробное объяснение." in app.body.get("1.0", "end-1c")
    assert not app.links
    app.details_button.invoke()
    assert app.body.get("1.0", "end-1c") == "Другой ответ."

    question = "Чем занимается ФСО?"
    app.handle("heard", {"text": question, "delay": 0, "turn": 4})
    app.pin_button.invoke()
    waiting = app.body.get("1.0", "end-1c")
    app.entry.insert(0, next_q)
    app.type_question()
    app.handle("answer", {"text": next_q, "question": question, "answer": "Иная тема."})
    assert app.question_label.cget("text") == question
    assert app.body.get("1.0", "end-1c") == waiting and not app.links
    app.handle("answer", dict(row, text=question))
    assert app.body.get("1.0", "end-1c") == row["answer"]
    assert app.links == [(row["source"], row["url"])]
    app.pin_button.invoke()


def main(package):
    sys.path.insert(0, str(package / "app"))
    with tempfile.TemporaryDirectory() as work:
        os.environ["LOCALAPPDATA"] = work
        ui = runpy.run_path(str(package / "app/overlay.pyw"))
        tk = ui["tk"]
        overlay = ui["Overlay"]
        prefs = Path(work) / "RP Copilot" / "settings.json"
        prefs.parent.mkdir()
        prefs.write_text('{"opacity": "broken", "device": "Test headphones"}')
        # This check needs no sound devices and uses only the packaged database.
        with patch.object(overlay, "get_devices"):
            root = tk.Tk()
            app = overlay(root)
            app.refresh_at = float("inf")
            try:
                root.update()
                assert 0.9 < float(root.attributes("-alpha")) < 1
                menu_name = app.actions.entrycget("Непрозрачность окна", "menu")
                choices = app.actions.nametowidget(menu_name)
                for label in ("86%", "100%"):
                    choices.invoke(label)
                    pct = int(label[:-1])
                    assert abs(float(root.attributes("-alpha")) - pct / 100) < 0.01
                    saved = json.loads(prefs.read_bytes())
                    assert (
                        saved["opacity"] == pct and saved["device"] == "Test headphones"
                    )

                link = "https://example.com/rules#12.1"
                row = {
                    "text": "Чем занимается эта служба?",
                    "question": "Функции ФСО",
                    "answer": "Государственная охрана.",
                    "full_answer": "Служба отвечает за государственную охрану. Полная формулировка.",
                    "source": "ПГО · п. 12.1",
                    "url": link,
                    "delay": 0.4,
                }
                check_pinning(app, row)
                app.handle("answer", row)
                root.update()
                assert "12.1" in app.source_button.cget("text")
                with patch.object(ui["webbrowser"], "open") as opened:
                    app.source_button.event_generate("<ButtonPress-1>", x=5, y=5)
                    app.source_button.event_generate("<ButtonRelease-1>", x=5, y=5)
                    root.update()
                    opened.assert_called_once_with(link)
                    opened.reset_mock()
                    app.source_button.focus_force()
                    root.update()
                    app.source_button.event_generate("<space>")
                    root.update()
                    opened.assert_called_once_with(link)
                assert "База" in app.answer_info.get()

                other = "https://example.com/rules#12.2"
                app.handle(
                    "answer",
                    dict(row, related=[{"title": "ПГО · п. 12.2", "url": other}]),
                )
                root.update()
                assert (
                    app.source_picker.winfo_ismapped()
                    and app.source_menu.index("end") == 1
                )
                with patch.object(ui["webbrowser"], "open") as opened:
                    app.source_menu.invoke(1)
                    opened.assert_called_once_with(other)

                app.handle(
                    "ai", {"answer": "Общий ответ.", "source": "Ответ ИИ · вне базы"}
                )
                root.update()
                assert "ИИ" in app.answer_info.get()
                assert (
                    not app.source_picker.winfo_ismapped()
                    and not app.source_button.winfo_ismapped()
                )
                assert not app.links

                app.handle("answer", dict(row, text="Очень длинный вопрос " * 24))
                root.geometry("385x292")
                root.update()
                ask = next(
                    w
                    for w in app.entry.master.winfo_children()
                    if w.winfo_class() == "Button"
                )
                for widget in (
                    app.body,
                    app.entry,
                    app.source_button,
                    app.button,
                    ask,
                    app.pin_button,
                    app.details_button,
                ):
                    assert widget.winfo_ismapped(), str(widget)
                    assert (
                        widget.winfo_rooty() + widget.winfo_height()
                        <= root.winfo_rooty() + root.winfo_height()
                    )
                    assert widget.winfo_rootx() >= root.winfo_rootx()
                    assert (
                        widget.winfo_rootx() + widget.winfo_width()
                        <= root.winfo_rootx() + root.winfo_width()
                    )
                for control in (
                    app.source_button,
                    app.button,
                    app.pin_button,
                    app.details_button,
                    ask,
                ):
                    assert control.winfo_width() >= control.winfo_reqwidth(), (
                        control.cget("text")
                    )
                assert app.body.winfo_height() >= 40
                assert app.body.tag_ranges("brief")
                assert app.level.winfo_height() <= root.winfo_fpixels("4p")
                if sys.platform == "win32":
                    root.state("zoomed")
                    root.update()
                    assert root.state() == "zoomed" and app.body.winfo_height() > 40
                    root.state("normal")
                    root.update()
                assert root.resizable() == (1, 1)
            finally:
                app.close()

            root = tk.Tk()
            root.tk.call("tk", "scaling", 2.0)  # 144 DPI / 150% Windows display scale.
            app = overlay(root)
            app.refresh_at = float("inf")
            try:
                root.geometry("385x292")
                app.handle("answer", row)
                root.update()
                assert float(root.attributes("-alpha")) == 1.0
                assert root.winfo_width() >= 570
                for control in (
                    app.source_button,
                    app.button,
                    app.pin_button,
                    app.details_button,
                    app.entry.master.winfo_children()[-1],
                ):
                    assert control.winfo_width() >= control.winfo_reqwidth(), (
                        control.cget("text")
                    )
            finally:
                app.close()
    print(
        "Overlay pinning, details, opacity, sources, AI labels, keyboard and layout: OK",
        flush=True,
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
