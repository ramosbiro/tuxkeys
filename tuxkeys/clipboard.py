"""The clipboard: pasting what no key can type, and remembering what was copied.

To insert an emoji or an older copy: copy it, press Shift+Insert, give the
clipboard back. Shift+Insert pastes everywhere, terminals included; those read
the primary selection, so both are set.
"""
import shutil
import subprocess
import threading

from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

from . import store
from .keycodes import KEYS

TEXT, IMAGE, FILE = "text/plain", "image/png", "text/uri-list"
SECRET = "x-kde-passwordManagerHint"   # password managers mark their copies with it
GIVE_BACK = 900                        # ms: slow applications read the clipboard late
MOST, LARGEST = 40, 8_000_000          # copies to remember, and bytes in one


def _output(*command):
    try:
        return subprocess.run(command, capture_output=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return b""


class _Wayland:
    """wl-clipboard works without focus, which a keyboard never has."""

    def __init__(self):
        self._quiet = ["--sensitive"] if b"--sensitive" in _output("wl-copy", "--help") else []  # stay out of other histories
        self._watcher = None

    def read(self, primary=False):
        paste = ["wl-paste", "--no-newline"] + ["--primary"] * primary
        kinds = _output(*paste, "--list-types").decode(errors="replace").split("\n")
        if SECRET in kinds:
            return None
        kind = next((k for k in ("text/plain;charset=utf-8", TEXT, IMAGE) if k in kinds), None)
        content = _output(*paste, "--type", kind) if kind else b""
        return (IMAGE if kind == IMAGE else TEXT, content) if content else None

    def write(self, item, primary=False, quiet=False):
        command = ["wl-copy"] + ["--primary"] * primary
        command += (self._quiet if quiet else []) + ["--type", item[0]] if item else ["--clear"]
        try:
            subprocess.run(command, input=item[1] if item else b"", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
        except (OSError, subprocess.SubprocessError):
            pass

    def watch(self, copied):
        def follow():
            for _line in self._watcher.stdout:
                item = self.read()
                if item:
                    GLib.idle_add(copied, item)
        self._watcher = subprocess.Popen(["wl-paste", "--watch", "echo"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        threading.Thread(target=follow, daemon=True).start()

    def close(self):
        if self._watcher:
            self._watcher.terminate()


class _X11:
    """XWayland included."""

    def __init__(self):
        self._boards = [Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD), Gtk.Clipboard.get(Gdk.SELECTION_PRIMARY)]

    def read(self, primary=False):
        board = self._boards[primary]
        known, targets = board.wait_for_targets()
        if known and SECRET in [target.name() for target in targets]:
            return None
        text = board.wait_for_text()
        if text:
            return TEXT, text.encode()
        image = board.wait_for_image()
        return (IMAGE, image.save_to_bufferv("png", [], [])[1]) if image else None

    def write(self, item, primary=False, quiet=False):
        board = self._boards[primary]
        if not item:
            board.clear()
        elif item[0] == FILE:
            _own_files(board, item[1])
        elif item[0] == TEXT:
            board.set_text(item[1].decode(errors="replace"), -1)
        else:
            board.set_image(picture(item[1]))

    def watch(self, copied):
        def changed(*_arguments):
            item = self.read()
            if item:
                copied(item)
        self._boards[0].connect("owner-change", changed)

    def close(self):
        pass


def _own_files(board, uris):
    """GTK 3 has no binding for this call in Python: hand the file over with xclip."""
    if shutil.which("xclip"):
        subprocess.run(["xclip", "-selection", "clipboard", "-t", FILE], input=uris, timeout=3)
    else:
        board.set_text(GLib.filename_from_uri(uris.decode().strip())[0], -1)


def picture(content):
    loader = GdkPixbuf.PixbufLoader()
    try:
        loader.write(content)
        loader.close()
        return loader.get_pixbuf()
    except GLib.Error:
        return None


class Clipboard:
    """Inserts things and keeps the history, on this computer only."""

    def __init__(self, device, config):
        wayland = type(Gdk.Display.get_default()).__name__.startswith("GdkWayland")
        self._system = (_Wayland() if shutil.which("wl-copy") else None) if wayland else _X11()
        self._device, self._config = device, config
        self._saved, self._timer, self._queue, self._pasting = [], 0, [], False
        self._watching = False
        self.load()
        self.follow()

    # ---- history ---------------------------------------------------------

    @property
    def items(self):
        return self.pinned + self.recent

    def load(self):
        self.pinned, self.recent = store.load_copies()

    def follow(self):
        if self._system and self._config["clipboard_history"] and not self._watching:
            self._watching = True
            self._system.watch(self._copied)

    def _copied(self, item):
        ours = self._pasting or not self._config["clipboard_history"]
        if not ours and item[1].strip() and len(item[1]) <= LARGEST and item not in self.pinned:
            self.recent = ([item] + [other for other in self.recent if other != item])[:MOST]
            self._save()
        return False

    def pin(self, item, pinned):
        self.forget(item, save=False)
        (self.pinned if pinned else self.recent).insert(0, item)
        self._save()

    def forget(self, item, save=True):
        self.pinned = [other for other in self.pinned if other != item]
        self.recent = [other for other in self.recent if other != item]
        if save:
            self._save()

    def clear(self):
        """Everything that is not pinned, and what is on the clipboard now."""
        self.recent = []
        self._save()
        if self._system:
            for primary in (False, True):
                self._system.write(None, primary)

    def _save(self):
        store.save_copies(self.pinned, self.recent)

    def insert_sticker(self, path):
        """Pictures go as pictures; only a file keeps a GIF moving."""
        with open(path, "rb") as file:
            content = file.read()
        image = None if path.endswith(".gif") else picture(content)
        if path.endswith(".png"):
            self.insert((IMAGE, content))
        elif image:
            self.insert((IMAGE, image.save_to_bufferv("png", [], [])[1]))
        else:
            self.insert((FILE, (GLib.filename_to_uri(path, None) + "\r\n").encode()))

    # ---- inserting -------------------------------------------------------

    def insert(self, item):
        if self._system and self._device.ready:
            self._queue.append((TEXT, item.encode()) if isinstance(item, str) else item)
            if len(self._queue) == 1:
                self._next()

    def paste(self):
        """What is on the clipboard now; terminals would paste the selection otherwise."""
        item = self._system.read() if self._system and not self._pasting else None
        if item:
            self.insert(item)
        else:
            self._paste_keys()

    def _next(self):
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        if not self._pasting:
            self._pasting = True
            self._saved = [self._system.read(primary) for primary in (False, True)]
        for primary in (False, True):
            self._system.write(self._queue[0], primary, quiet=True)
        GLib.timeout_add(40, self._paste)

    def _paste_keys(self):
        for name in ("LEFTSHIFT", "INSERT"):
            self._device.press(KEYS[name])
        for name in ("INSERT", "LEFTSHIFT"):
            self._device.release(KEYS[name])

    def _paste(self):
        self._paste_keys()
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
        self._timer = 0
        for primary, item in zip((False, True), self._saved):
            self._system.write(item, primary)
        GLib.timeout_add(400, self._rest)  # our own last write must not enter the history
        return False

    def _rest(self):
        if not self._queue and not self._timer:
            self._pasting = False
        return False

    def close(self):
        if self._timer:
            GLib.source_remove(self._timer)
            self._give_back()
        if self._system:
            self._system.close()
