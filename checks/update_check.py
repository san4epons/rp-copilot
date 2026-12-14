"""Exercise the shipped Windows menu against the public GitHub release."""

import os
import runpy
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from unittest.mock import patch

package = Path(sys.argv[1]).resolve()
os.chdir(package)
sys.path.insert(0, str(package / "app"))
import app_update

with tempfile.TemporaryDirectory() as work:
    os.environ["LOCALAPPDATA"] = work
    ui = runpy.run_path(str(package / "app/overlay.pyw"))
    root = ui["tk"].Tk()
    app = ui["Overlay"](root)
    app.refresh_at = float("inf")
    menu = "Скачать обновление приложения"

    def wait_done():
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline and app.downloading_app:
            root.update()
            time.sleep(0.025)
        assert not app.downloading_app, app.update_note.cget("text")
        assert app.actions.entrycget(menu, "state") == "normal"

    try:
        assert app_update.downloads_folder().is_absolute()
        dest = Path(work) / "Мои загрузки"
        with patch.object(app_update, "downloads_folder", return_value=dest):
            with patch.object(app_update, "VERSION", "9999.0.0"):
                app.actions.invoke(menu)
                wait_done()
                assert "актуальная версия" in app.update_note.cget("text")
                assert not dest.exists()
            with patch.object(app_update, "VERSION", "0.0.0"):
                app.actions.invoke(menu)
                assert app.actions.entrycget(menu, "state") == "disabled"
                app.entry.insert(0, "ПГО п. 1.2")
                app.type_question()
                wait_done()
                root.update()
                path = app.downloaded_archive
                assert path and path.parent == dest, app.update_note.cget("text")
                with zipfile.ZipFile(path) as archive:
                    assert archive.testzip() is None
                    assert "RP Copilot/RP Copilot.exe" in archive.namelist()
                    assert "RP Copilot/app/base/cards.json" in archive.namelist()
                with patch.object(os, "startfile") as explorer:
                    app.update_note.event_generate("<Button-1>")
                    root.update()
                    explorer.assert_called_once_with(str(dest))
                assert app.links and "1.2" in app.links[0][0]
                print(
                    f"Menu downloaded {path.name}: {path.stat().st_size} bytes and verified the ZIP. Search remained available.",
                    flush=True,
                )
    finally:
        app.close()
