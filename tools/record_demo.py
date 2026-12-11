"""Record a short GIF of the real KiraPatch window: drag highlight, add ROMs, set odds, patch.

Patches copies of the clean ROMs in a temp folder; the window opens on screen while it records.

    python tools/record_demo.py assets/media/kirapatch_demo.gif [dark|light]
"""
import ctypes
import json
import shutil
import sys
import tempfile
import threading
import time
from ctypes import wintypes
from pathlib import Path

from PIL import Image, ImageGrab

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tools'))
import webview  # noqa: E402
import kira_patch_gui as g  # noqa: E402
from rom_paths import find_rom  # noqa: E402

out_gif = Path(sys.argv[1])
theme = sys.argv[2] if len(sys.argv) > 2 else 'dark'
work = Path(tempfile.mkdtemp(prefix='kirapatch_demo_'))
roms = []
for crc, name in ((0xDD88761C, 'FireRed.gba'), (0x1F1C08FB, 'Emerald.gba'), (0xAEAC73E6, 'Ruby.gba')):
    dst = work / name
    shutil.copyfile(find_rom(crc), dst)
    roms.append(dst)

api = g.Api([])
api._settings = {'theme': theme, 'odds': 64}       # don't touch the user's saved settings
g.save_settings = lambda settings: None
window = webview.create_window('KiraPatch', url=str(g.resource_path('ui', 'index.html')), js_api=api,
                               width=820, height=540, resizable=False,
                               background_color=g.WINDOW_BG[theme])
api._window = window
frames, durations = [], []
DPI = ctypes.windll.user32
DPI.SetProcessDPIAware()


def rect():
    hwnd = window.native.Handle.ToInt32()
    r = wintypes.RECT()
    # client area in screen coordinates (no title bar)
    ctypes.windll.user32.GetClientRect(hwnd, ctypes.byref(r))
    pt = wintypes.POINT(0, 0)
    ctypes.windll.user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return (pt.x, pt.y, pt.x + r.right, pt.y + r.bottom)


def grab(seconds, fps=12):
    end = time.time() + seconds
    while time.time() < end:
        t = time.time()
        frames.append(ImageGrab.grab(bbox=rect(), all_screens=True).convert('RGB'))
        durations.append(int(1000 / fps))
        time.sleep(max(0, 1 / fps - (time.time() - t)))


def script():
    time.sleep(2.5)                                  # let the page boot
    g.apply_title_bar(window, theme)
    window.evaluate_js(f"applyTheme('{theme}', false); setOdds(64); state.roms = []; render(); setStatus('')")
    time.sleep(0.5)
    grab(0.8)
    window.evaluate_js('KP.setDragging(true)')
    grab(0.7)
    window.evaluate_js('KP.setDragging(false)')
    items = [g.inspect_rom(p) for p in roms]
    window.evaluate_js(f'KP.addInspected({json.dumps(items)})')
    grab(0.9)
    for odds in (128, 64, 32):                       # the slider moving
        window.evaluate_js(f'setOdds({odds})')
        grab(0.25)
    grab(0.5)
    window.evaluate_js('patchAll()')
    t0 = time.time()
    while time.time() - t0 < 20:
        grab(0.25)
        if window.evaluate_js("state.roms.every(r => r.state === 'done')"):
            break
    grab(1.6)
    window.destroy()


window.events.loaded += lambda: threading.Thread(target=script, daemon=True).start()
webview.start(private_mode=True)

# Shrink a little and keep the palette small, so the GIF stays light.
w, h = frames[0].size
scale = 640 / w
small = [f.resize((640, int(h * scale)), Image.LANCZOS) for f in frames]
pal = small[len(small) // 2].quantize(colors=128, method=Image.Quantize.MEDIANCUT)
q = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in small]
durations[-1] = 1800
q[0].save(out_gif, save_all=True, append_images=q[1:], duration=durations, loop=0, optimize=True, disposal=1)
shutil.rmtree(work, ignore_errors=True)
print(f'{out_gif}: {len(q)} frames, {out_gif.stat().st_size // 1024} KB')
