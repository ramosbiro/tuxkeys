"""Every Unicode emoji, and how to put one into any application.

No physical key types an emoji, so it goes through the clipboard: copy, press
Shift+Insert, give the clipboard back. Shift+Insert pastes everywhere, terminals
included; terminals read the primary selection, so both are set.
"""
import functools
import json
import os
import shutil
import subprocess

from gi.repository import Gdk, GLib, Gtk

from .keycodes import KEYS

RECENT = 24
TABS = "🕘😀👋🐻🍔🚗⚽💡🔣🏁"  # recent, then Unicode's nine groups
GIVE_BACK = 900  # ms: slow applications read the clipboard late


@functools.lru_cache(maxsize=1)
def data():
    with open(os.path.join(os.path.dirname(__file__), "emoji.json"), encoding="utf-8") as file:
        return json.load(file)


def count():
    return sum(map(len, data()["groups"])) + sum(map(len, data()["tones"].values()))


def tones(emoji):
    return data()["tones"].get(emoji, [])


def remember(config, emoji):
    config.change(recent_emoji=([emoji] + [e for e in config["recent_emoji"] if e != emoji])[:RECENT])


class _WlClipboard:
    """wl-clipboard works without focus, which a keyboard never has."""

    def __init__(self):
        text = subprocess.run(["wl-copy", "--help"], capture_output=True, text=True).stdout
        self._quiet = ["--sensitive"] if "--sensitive" in text else []  # stay out of clipboard history

    def _flags(self, primary):
        return ["--primary"] if primary else []

    def read(self):
        saved = []
        for primary in (False, True):
            paste = ["wl-paste", "--no-newline"] + self._flags(primary)
            try:
                kinds = subprocess.run(paste + ["--list-types"], capture_output=True, text=True, timeout=1).stdout.split("\n")
                kind = next((k for k in ("text/plain;charset=utf-8", "text/plain", "image/png", "text/uri-list") if k in kinds), None)
                saved.append((kind, subprocess.run(paste + ["--type", kind], capture_output=True, timeout=2).stdout) if kind else None)
            except (OSError, subprocess.SubprocessError):
                saved.append(None)
        return saved

    def write(self, content, primary, quiet=False):
        command = ["wl-copy"] + self._flags(primary)
        if content:
            kind, value = content
            command += (self._quiet if quiet else []) + ["--type", "text/plain" if kind.startswith("text/plain") else kind]
        else:
            command, value = command + ["--clear"], b""
        try:
            subprocess.run(command, input=value, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2)
        except (OSError, subprocess.SubprocessError):
            pass

    def put(self, text):
        for primary in (False, True):
            self.write(("text/plain", text.encode()), primary, quiet=True)

    def restore(self, saved):
        for primary, content in zip((False, True), saved):
            self.write(content, primary)


class _GtkClipboard:
    """X11, XWayland included."""

    def __init__(self):
        self._boards = [Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD), Gtk.Clipboard.get(Gdk.SELECTION_PRIMARY)]

    def read(self):
        return [(board.wait_for_text(), board.wait_for_image()) for board in self._boards]

    def put(self, text):
        for board in self._boards:
            board.set_text(text, -1)

    def restore(self, saved):
        for board, (text, image) in zip(self._boards, saved):
            if text is not None:
                board.set_text(text, -1)
            elif image is not None:
                board.set_image(image)
            else:
                board.clear()


class Inserter:
    def __init__(self, device):
        wayland = type(Gdk.Display.get_default()).__name__.startswith("GdkWayland")
        self._device, self._saved, self._timer, self._queue = device, None, 0, []
        self._clipboard = (_WlClipboard() if shutil.which("wl-copy") else None) if wayland else _GtkClipboard()

    @property
    def ready(self):
        return self._clipboard is not None and self._device.ready

    def insert(self, text):
        if not self.ready:
            return
        self._queue.append(text)
        if len(self._queue) == 1:
            self._next()

    def _next(self):
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        if self._saved is None:
            self._saved = self._clipboard.read()
        self._clipboard.put(self._queue[0])
        GLib.timeout_add(40, self._paste)

    def _paste(self):
        for name in ("LEFTSHIFT", "INSERT"):
            self._device.press(KEYS[name])
        for name in ("INSERT", "LEFTSHIFT"):
            self._device.release(KEYS[name])
        GLib.timeout_add(120, self._pasted)
        return False

    def _pasted(self):
        self._queue.pop(0)
        if self._queue:
            self._next()
        else:
            self._timer = GLib.timeout_add(GIVE_BACK, self._give_back)
        return False

    def _give_back(self):
        saved, self._saved, self._timer = self._saved, None, 0
        self._clipboard.restore(saved)
        return False
