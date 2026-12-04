#!/usr/bin/env python3
"""KiraPatch desktop window.

The interface is plain HTML/CSS/JS (assets/ui/index.html) shown in a native
window through pywebview, which uses the Edge WebView2 runtime built into
Windows 10/11. This file is the Python side: it inspects ROMs, patches them
with shiny_patcher and remembers a couple of preferences.
"""
from __future__ import annotations

import base64
import ctypes
import json
import os
import platform
import subprocess
import sys
import threading
import webbrowser
import zlib
from pathlib import Path
from urllib.parse import urlencode

import webview
from webview.dom import DOMEventHandler

import shiny_patcher as sp

APP_VERSION = "3.1.1"
ISSUES_URL = "https://github.com/eightmouse/KiraPatch/issues/new"
PATCH_MODE = "auto"
MAX_ROM_BYTES = 32 * 1024 * 1024
ROM_SUFFIXES = {".gba", ".rom"}

GAMES = {
    "AXVE": ("ruby", "Ruby"),
    "AXPE": ("sapphire", "Sapphire"),
    "BPEE": ("emerald", "Emerald"),
    "BPRE": ("firered", "FireRed"),
    "BPGE": ("leafgreen", "LeafGreen"),
}
WINDOW_BG = {"light": "#FFFFFF", "dark": "#141417"}


def resource_path(*parts: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base.joinpath("assets", *parts)


def settings_path() -> Path:
    root = Path(os.environ.get("APPDATA") or Path.home())
    return root / "KiraPatch" / "settings.json"


def load_settings() -> dict:
    try:
        return json.loads(settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_settings(settings: dict) -> None:
    path = settings_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    except OSError:
        pass


def region_of(spec: sp.RomSpec) -> str:
    name = spec.name
    if "(" in name and ")" in name:
        return name[name.index("(") + 1:name.index(")")]
    return ""


def inspect_rom(path: Path) -> dict:
    """Describe a file for the ROM list. Never raises."""
    item = {"path": str(path), "title": path.name, "meta": "", "game": "", "supported": False, "message": ""}
    try:
        if path.suffix.lower() not in ROM_SUFFIXES:
            item["meta"] = "Not a .gba file"
            item["message"] = "Only .gba or .rom files can be patched."
            return item
        size = path.stat().st_size
        if size > MAX_ROM_BYTES:
            item["meta"] = "Too large for a GBA ROM"
            return item
        crc = zlib.crc32(path.read_bytes()) & 0xFFFFFFFF
    except OSError as exc:
        item["meta"] = "Can't read file"
        item["message"] = str(exc)
        return item
    spec = sp.ROM_SPECS_BY_CRC.get(crc)
    if spec is None:
        item["meta"] = f"Unknown CRC 0x{crc:08X}"
        if ".shiny_1in" in path.name.lower():
            item["message"] = "This one is already patched. Pick your original, clean ROM instead."
        else:
            item["message"] = "Only clean, unmodified ROMs can be patched."
        return item
    key, title = GAMES.get(spec.game_code, ("", spec.name))
    item.update(title=title, game=key, meta=f"{region_of(spec)} · Rev {spec.revision}")
    if not sp.reroll_supported(spec):
        item["message"] = "This revision isn't supported yet."
        return item
    item.update(supported=True, message=path.name)
    return item


def patch_one(path: Path, odds: int) -> dict:
    """Patch one ROM to a new file next to it. Returns a result for the UI."""
    try:
        data = bytearray(path.read_bytes())
        spec = sp.ROM_SPECS_BY_CRC.get(zlib.crc32(data) & 0xFFFFFFFF)
        if spec is None:
            return {"ok": False, "error": "This isn't a supported clean ROM."}
        plan = sp.build_odds_plan(int(odds), PATCH_MODE)
        sp.patch_data(data, spec, plan)
        output = sp.unique_output_path(sp.default_output_path(path, int(odds)))
        if output.resolve() == path.resolve():
            return {"ok": False, "error": "Refusing to overwrite the original ROM."}
        output.write_bytes(data)
        return {"ok": True, "output": str(output), "output_name": output.name}
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}
    except Exception as exc:  # never leave the window stuck on "Patching..."
        return {"ok": False, "error": f"Unexpected error: {exc}"}


class Api:
    """Methods the page calls through window.pywebview.api."""

    def __init__(self, startup: list[Path]) -> None:
        self._window: webview.Window | None = None
        self._settings = load_settings()
        self._startup = startup
        self._lock = threading.Lock()

    def get_info(self) -> dict:
        logo = resource_path("logo.png")
        logo_uri = ""
        if logo.exists():
            logo_uri = "data:image/png;base64," + base64.b64encode(logo.read_bytes()).decode("ascii")
        return {
            "version": APP_VERSION,
            "games": "Ruby · Sapphire · Emerald · FireRed · LeafGreen",
            "theme": self._settings.get("theme"),
            "odds": self._settings.get("odds", 64),
            "logo": logo_uri,
            "startup": [inspect_rom(p) for p in self._startup],
        }

    def pick_files(self) -> list[dict]:
        if self._window is None:
            return []
        start = self._settings.get("last_folder", "")
        chosen = self._window.create_file_dialog(
            webview.FileDialog.OPEN,
            directory=start if start and Path(start).is_dir() else "",
            allow_multiple=True,
            file_types=("GBA ROMs (*.gba;*.rom)", "All files (*.*)"),
        )
        if not chosen:
            return []
        paths = [Path(p) for p in chosen]
        self._settings["last_folder"] = str(paths[0].parent)
        save_settings(self._settings)
        return [inspect_rom(p) for p in paths]

    def inspect(self, paths: list[str]) -> list[dict]:
        return [inspect_rom(Path(p)) for p in paths]

    def patch(self, path: str, odds: int) -> dict:
        with self._lock:
            return patch_one(Path(path), odds)

    def set_theme(self, theme: str) -> None:
        if theme in WINDOW_BG:
            self._settings["theme"] = theme
            save_settings(self._settings)
            apply_title_bar(self._window, theme)

    def set_odds(self, odds: int) -> None:
        self._settings["odds"] = int(odds)
        save_settings(self._settings)

    def report_bug(self, context: dict) -> None:
        """Open a pre-filled GitHub issue in the browser. Nothing is sent from here:
        the person sees the text, edits it and submits it themselves."""
        roms = [str(r)[:120] for r in (context.get("roms") or [])][:10]
        details = "\n".join([
            f"- KiraPatch {APP_VERSION}",
            f"- Windows {platform.release()} ({platform.version()})",
            f"- Odds: 1 in {int(context.get('odds') or 0)}",
            "- ROMs: " + ("; ".join(roms) if roms else "none added"),
            f"- Last message: {str(context.get('status') or '-')[:200]}",
        ])
        body = (
            "**What happened?**\n\n\n"
            "**What did you expect?**\n\n\n"
            "**Game, emulator and where in the game (route, starter, egg...)**\n\n\n"
            "**Steps to reproduce**\n1. \n\n"
            "(Saves or screenshots help a lot: drag them into this box.)\n\n"
            "---\n" + details + "\n"
        )
        webbrowser.open(ISSUES_URL + "?" + urlencode({"title": "Bug: ", "body": body, "labels": "bug"}))

    def show_in_folder(self, path: str) -> None:
        target = Path(path)
        if sys.platform == "win32" and target.exists():
            subprocess.Popen(["explorer", "/select,", str(target)])
        elif target.parent.exists():
            webbrowser_open(target.parent)


def webbrowser_open(folder: Path) -> None:
    webbrowser.open(folder.as_uri())


def apply_title_bar(window: webview.Window | None, theme: str) -> None:
    """Match the Windows title bar to the page theme (Windows 10 20H1+ / 11)."""
    if window is None or sys.platform != "win32":
        return
    try:
        hwnd = window.native.Handle.ToInt32()
        dark = ctypes.c_int(1 if theme == "dark" else 0)
        for attribute in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (new, old)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(dark), ctypes.sizeof(dark)) == 0:
                break
        caption = ctypes.c_int(int(WINDOW_BG[theme][5:7] + WINDOW_BG[theme][3:5] + WINDOW_BG[theme][1:3], 16))
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(caption), ctypes.sizeof(caption))  # caption colour
    except Exception:
        pass


def on_loaded(window: webview.Window, api: Api) -> None:
    def on_drop(event: dict) -> None:
        window.evaluate_js("KP.setDragging(false)")
        files = (event.get("dataTransfer") or {}).get("files") or []
        paths = [f.get("pywebviewFullPath") for f in files if f.get("pywebviewFullPath")]
        if paths:
            items = [inspect_rom(Path(p)) for p in paths]
            window.evaluate_js(f"KP.addInspected({json.dumps(items)})")

    window.dom.document.events.drop += DOMEventHandler(on_drop, True, True)
    theme = api._settings.get("theme")
    if theme:
        apply_title_bar(window, theme)


def main() -> int:
    startup = [Path(a) for a in sys.argv[1:] if Path(a).is_file()]
    api = Api(startup)
    theme = api._settings.get("theme", "light")
    window = webview.create_window(
        "KiraPatch",
        url=str(resource_path("ui", "index.html")),
        js_api=api,
        width=820,
        height=540,
        min_size=(720, 480),
        background_color=WINDOW_BG.get(theme, WINDOW_BG["light"]),
    )
    api._window = window
    window.events.loaded += lambda: on_loaded(window, api)
    webview.start(private_mode=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
