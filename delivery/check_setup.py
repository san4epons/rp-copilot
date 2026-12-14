"""Activate the shipped menu on Windows, install the model, and make a real local request."""
import json
import os
import runpy
import sys
import time
from pathlib import Path

package = Path(sys.argv[1]).resolve()
os.chdir(package)
sys.path.insert(0, str(package / 'app'))
from components import api, models
from ai_answers import LOCAL_MODEL

ui = runpy.run_path(str(package / 'app/overlay.pyw'))
root = ui['tk'].Tk()
app = ui['Overlay'](root)
assert not app.ai.get(), 'Expected clean first-run settings'
print('Existing local models before setup:', models(), flush=True)
app.actions.invoke('Локальный ИИ · Qwen (автоустановка)')
last_print = 0
limit = time.monotonic() + 1500
while time.monotonic() < limit and not app.ai_ready:
    root.update()
    if time.monotonic() - last_print > 10:
        print(app.status.get(), flush=True); last_print = time.monotonic()
    if not app.ai.get():
        raise RuntimeError(app.status.get())
    time.sleep(.04)
assert app.ai_ready and app.replies.online and LOCAL_MODEL in models(), app.status.get()
with api('generate', {'model': LOCAL_MODEL, 'prompt': 'Скажи привет.', 'stream': False, 'options': {'num_predict': 12}}, timeout=120) as r:
    assert json.load(r)['response'].strip()
app.close()
print('Ready: local generation works after activating the menu.', flush=True)
