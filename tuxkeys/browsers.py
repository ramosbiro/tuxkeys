"""Chrome and its relatives only tell which field has the focus when they are opened with an accessibility option.
Flatpaks read options from a file of their own; the others get a launcher in the home folder. Switching off undoes both."""
import os
import re

from gi.repository import GLib

OPTION = "--force-renderer-accessibility"
MARK = "X-TuxKeys=1"
FLATPAKS = {"com.google.Chrome": "chrome", "com.google.ChromeDev": "chrome", "org.chromium.Chromium": "chromium", "com.brave.Browser": "brave", "com.microsoft.Edge": "edge",
            "com.vivaldi.Vivaldi": "vivaldi", "com.opera.Opera": "opera", "io.github.ungoogled_software.ungoogled_chromium": "chromium"}
LAUNCHERS = ("google-chrome", "com.google.Chrome", "google-chrome-beta", "google-chrome-unstable", "chromium", "chromium-browser", "org.chromium.Chromium", "brave-browser", "microsoft-edge", "vivaldi-stable", "opera", "helium", "thorium-browser")


def with_option(launcher):
    """The same launcher, with the option after the program in each command."""
    def add(found):
        words = found[2].split(" ")
        place = 1
        if words[0].rpartition("/")[2] == "env":
            while place < len(words) and ("=" in words[place] or words[place].startswith("-")):
                place += 1
            place += 1
        return f"{found[1]}{' '.join(words[:place] + [OPTION] + words[place:])}"
    text = re.sub(r"(?m)^(Exec=)(.+)$", lambda found: found[0] if OPTION in found[2] else add(found), launcher)
    return re.sub(r"(?m)^\[Desktop Entry\]$", "[Desktop Entry]\n" + MARK, text, count=1)


def _read(path):
    try:
        with open(path, encoding="utf-8") as file:
            return file.read()
    except (OSError, UnicodeDecodeError):
        return None


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "w", encoding="utf-8") as file:
        file.write(text)
    os.replace(path + ".new", path)


def _places(home, system):
    """(files of options of the Flatpaks installed, [(launcher of the system, where ours goes)])."""
    flags = []
    for app, name in FLATPAKS.items():  # some systems make the folders in .var for browsers that are not there
        path = os.path.join(home, ".var/app", app, "config", name + "-flags.conf")
        if OPTION in (_read(path) or "") or any(os.path.exists(os.path.join(root, "app", app)) for root in (os.path.join(home, ".local/share/flatpak"), "/var/lib/flatpak")):
            flags.append(path)
    mine, launchers = os.path.join(home, ".local/share/applications"), []
    for name in LAUNCHERS:
        path = next((os.path.join(folder, "applications", name + ".desktop") for folder in system if "flatpak" not in folder and os.path.exists(os.path.join(folder, "applications", name + ".desktop"))), None)
        if path:
            launchers.append((path, os.path.join(mine, name + ".desktop")))
    return flags, launchers


def found(home=None, system=None):
    """Like _places, for this computer."""
    home = home or os.path.expanduser("~")
    return _places(home, system or [folder for folder in GLib.get_system_data_dirs() if not folder.startswith(home)])


def set_option(active, home=None, system=None):
    """Returns how many browsers were found."""
    flags, launchers = found(home, system)
    for path in flags:
        lines = (_read(path) or "").splitlines()
        if active != (OPTION in lines):
            lines = lines + [OPTION] if active else [line for line in lines if line != OPTION]
            if lines:
                _write(path, "\n".join(lines) + "\n")
            else:
                os.remove(path)
    for path, ours in launchers:
        now = _read(ours)
        if now is not None and MARK not in now:
            continue  # somebody made this one by hand: it stays as it is
        if active:
            wanted = with_option(_read(path) or "")
            if wanted != now:
                _write(ours, wanted)
        elif now is not None:
            os.remove(ours)
    return len(flags) + len(launchers)
