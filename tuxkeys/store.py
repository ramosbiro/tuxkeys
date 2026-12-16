"""What must not get lost: copies, stickers, and one backup file with everything.

Lives in ~/.local/share/tuxkeys, readable only by its owner.
"""
import base64
import hashlib
import io
import json
import os
import zipfile

from gi.repository import GLib

FOLDER = os.path.join(GLib.get_user_data_dir(), "tuxkeys")
STICKERS = os.path.join(FOLDER, "stickers")
COPIES = os.path.join(FOLDER, "clipboard.json")
PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".gif")
LARGEST = 30_000_000     # bytes in one sticker
MOST = 1_000_000_000     # bytes in a whole backup, unpacked
PRIVATE = ("plasma_keyboard", "starts")   # belong to this computer, not to the user


class NotABackup(Exception):
    pass


def _write(path, content):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    with open(os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as file:
        file.write(content)
    os.replace(path + ".new", path)


# ---- copies: (kind, bytes) pairs ---------------------------------------------

def _pack(items):
    return [[kind, content.decode("utf-8", "replace") if kind.startswith("text") else base64.b64encode(content).decode()] for kind, content in items]


def _unpack(items):
    return [(kind, content.encode() if kind.startswith("text") else base64.b64decode(content)) for kind, content in items]


def save_copies(pinned, recent):
    try:
        _write(COPIES, json.dumps({"pinned": _pack(pinned), "recent": _pack(recent)}, ensure_ascii=False).encode())
    except OSError:
        pass


def load_copies():
    try:
        with open(COPIES, encoding="utf-8") as file:
            saved = json.load(file)
        return _unpack(saved["pinned"]), _unpack(saved["recent"])
    except (OSError, ValueError, KeyError, TypeError):
        return [], []


# ---- stickers ----------------------------------------------------------------

def stickers():
    """Paths, newest first."""
    try:
        paths = [os.path.join(STICKERS, name) for name in os.listdir(STICKERS) if name.lower().endswith(PICTURES)]
        return sorted(paths, key=os.path.getmtime, reverse=True)
    except OSError:
        return []


def add_sticker(content, ending=".png"):
    """Returns its path. The same picture twice is one sticker."""
    if ending.lower() not in PICTURES or not content or len(content) > LARGEST:
        return None
    path = os.path.join(STICKERS, hashlib.sha256(content).hexdigest()[:20] + ending.lower())
    _write(path, content)
    return path


# ---- backup ------------------------------------------------------------------

def back_up(path, config):
    settings = {key: value for key, value in config.items() if key not in PRIVATE}
    with zipfile.ZipFile(path + ".new", "w", zipfile.ZIP_DEFLATED) as archive:
        if config["image"] and os.path.exists(config["image"]):
            name = "background" + os.path.splitext(config["image"])[1].lower()
            archive.write(config["image"], name)
            settings["image"] = name
        archive.writestr("config.json", json.dumps(settings, ensure_ascii=False, indent=2))
        if os.path.exists(COPIES):
            archive.write(COPIES, "clipboard.json")
        for sticker in stickers():
            archive.write(sticker, "stickers/" + os.path.basename(sticker))
    os.chmod(path + ".new", 0o600)
    os.replace(path + ".new", path)


def restore(path, config):
    """Puts everything back. Stickers of this computer are kept; nothing outside our folders is ever written."""
    try:
        with zipfile.ZipFile(path) as archive:
            if sum(info.file_size for info in archive.infolist()) > MOST:
                raise NotABackup
            files = {info.filename: archive.read(info) for info in archive.infolist() if not info.is_dir()}
        settings = json.load(io.BytesIO(files["config.json"]))
        if not isinstance(settings, dict) or "theme" not in settings:
            raise NotABackup
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as error:
        raise NotABackup from error
    image = os.path.basename(str(settings.get("image", "")))
    if image.startswith("background") and image in files and image.endswith(PICTURES):
        _write(os.path.join(FOLDER, image), files[image])
        settings["image"] = os.path.join(FOLDER, image)
    if "clipboard.json" in files:
        _write(COPIES, files["clipboard.json"])
    for name, content in files.items():
        if name.startswith("stickers/"):
            add_sticker(content, os.path.splitext(name)[1])
    config.load({key: value for key, value in settings.items() if key not in PRIVATE})
    config.change()
