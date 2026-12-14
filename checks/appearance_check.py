"""Exercise the shipped overlay's appearance controls without audio or network access."""

import json
import os
import runpy
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch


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
                    "answer": "Государственная охрана.",
                    "source": "ПГО · п. 12.1",
                    "url": link,
                    "delay": 0.4,
                }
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

                app.heard.set("Очень длинный вопрос " * 24)
                app.handle("answer", row)
                root.geometry("385x292")
                root.update()
                ask = next(
                    w
                    for w in app.entry.master.winfo_children()
                    if w.winfo_class() == "Button"
                )
                for widget in (app.body, app.entry, app.source_button, app.button, ask):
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
                for control in (app.source_button, app.button, ask):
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
                    app.entry.master.winfo_children()[-1],
                ):
                    assert control.winfo_width() >= control.winfo_reqwidth(), (
                        control.cget("text")
                    )
            finally:
                app.close()
    print(
        "Overlay opacity, persistence, sources, AI labels, keyboard and layout: OK",
        flush=True,
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
