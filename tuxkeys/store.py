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
BACKGROUNDS = os.path.join(FOLDER, "backgrounds")
PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".gif")
LARGEST = 30_000_000     # bytes in one sticker
WIDEST = 2560            # pixels of a background: photos of a phone are far larger than any keyboard
MOST = 1_000_000_000     # bytes in a whole backup, unpacked
PRIVATE = ("plasma_keyboard", "input_method", "starts")   # belong to this computer, not to the user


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


# ---- backgrounds ---------------------------------------------------------------

def keep_picture(path):
    """Our own copy, upright and not larger than needed: the theme survives even if the photo is moved. Returns its path."""
    from gi.repository import GdkPixbuf
    picture = GdkPixbuf.Pixbuf.new_from_file(path).apply_embedded_orientation()
    width, height = picture.get_width(), picture.get_height()
    if max(width, height) > WIDEST:
        share = WIDEST / max(width, height)
        picture = picture.scale_simple(max(1, round(width * share)), max(1, round(height * share)), GdkPixbuf.InterpType.BILINEAR)
    kind, options = ("png", {}) if picture.get_has_alpha() else ("jpeg", {"quality": "90"})
    _done, content = picture.save_to_bufferv(kind, list(options), list(options.values()))
    ours = os.path.join(BACKGROUNDS, hashlib.sha256(content).hexdigest()[:20] + (".png" if kind == "png" else ".jpg"))
    _write(ours, content)
    return ours


def _looks(settings):
    """Every look in the settings: the one in use and those of the themes."""
    return [settings] + [one["look"] for one in settings.get("my_themes") or [] if isinstance(one, dict) and isinstance(one.get("look"), dict)]


# ---- backup ------------------------------------------------------------------

def back_up(path, config):
    settings = json.loads(json.dumps({key: value for key, value in config.items() if key not in PRIVATE}))
    with zipfile.ZipFile(path + ".new", "w", zipfile.ZIP_DEFLATED) as archive:
        pictures = {}
        for look in _looks(settings):
            image = look.get("image")
            if image and image not in pictures:
                pictures[image] = f"backgrounds/{len(pictures)}{os.path.splitext(image)[1].lower()}" if os.path.exists(image) else ""
                if pictures[image]:
                    archive.write(image, pictures[image])
            look["image"] = pictures.get(image, "")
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
    for look in _looks(settings):
        image = str(look.get("image") or "")
        if image in files and image.endswith(PICTURES) and (image.startswith("backgrounds/") or image.startswith("background.")):
            look["image"] = os.path.join(BACKGROUNDS, hashlib.sha256(files[image]).hexdigest()[:20] + os.path.splitext(image)[1])
            _write(look["image"], files[image])
        else:
            look["image"] = ""
    if "clipboard.json" in files:
        _write(COPIES, files["clipboard.json"])
    for name, content in files.items():
        if name.startswith("stickers/"):
            add_sticker(content, os.path.splitext(name)[1])
    config.load({key: value for key, value in settings.items() if key not in PRIVATE})
    config.change()
