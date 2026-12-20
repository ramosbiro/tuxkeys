"""Keeps TuxKeys up to date: a few times a day it reads the checksums of the latest release, whose names tell the version.

A package is installed by the package manager: data/install-update runs `install` as root once the person gave
the password, and takes nothing from them but the version. A copy in the home folder is replaced in silence. Anything else, such as a git checkout or a distribution that packages it, is left alone.
"""
import io
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import threading
import time

from gi.repository import GLib

from . import __version__
from .fetch import Damaged, fetch

RELEASES = "https://github.com/ramosbiro/tuxkeys/releases"
LISTING = "https://api.github.com/repos/ramosbiro/tuxkeys/releases?per_page=20"  # test builds are not "latest": they are found here
OSTREE = "/run/ostree-booted"
EVERY, LARGEST = 4 * 3600, 40 << 20
QUIET = 4                         # checks in a row, five seconds apart, with nothing of ours on the screen
PART = "downloaded "
HERE = os.path.dirname(os.path.realpath(__file__))
HELPER = os.path.join(os.path.dirname(HERE), "install-update")
_NAMES = {"deb": r"tuxkeys_([0-9.]+)_all\.deb", "rpm": r"tuxkeys-([0-9.]+)-1\.noarch\.rpm", "home": r"tuxkeys-([0-9.]+)\.tar\.gz"}


def newest_tag(listing):
    """The highest version among the releases of the listing that can be installed (they have SHA256SUMS), test builds too."""
    import json
    versions = [one["tag_name"].lstrip("v") for one in json.loads(listing) if not one.get("draft") and any(a.get("name") == "SHA256SUMS" for a in one.get("assets", []))]
    versions = [v for v in versions if v.replace(".", "").isdigit()]
    return max(versions, key=numbers) if versions else None


def numbers(version):
    return tuple(int(part) for part in version.split(".") if part)


def newest(sums, kind):
    """What the release has for this kind of installation: (version, file name, sha256), or None."""
    for line in sums.splitlines():
        found = re.fullmatch(r"([0-9a-f]{64}) [ *](" + _NAMES[kind] + ")", line.strip())
        if found:
            return found[3], found[2], found[1]
    return None


def kind_of(folder=HERE):
    if folder == os.path.realpath(os.path.expanduser("~/.local/share/tuxkeys/tuxkeys")):
        return "home"
    for kind, command in (("deb", ("dpkg-query", "-S")), ("rpm", ("rpm", "-qf"))):
        try:
            if shutil.which(command[0]) and "tuxkeys" in subprocess.run([*command, os.path.join(folder, "app.py")], capture_output=True, text=True, timeout=20, check=True).stdout.split(":")[0]:
                return kind
        except (OSError, subprocess.SubprocessError):
            continue
    return None


def replace_home(content, folder):
    """The program is the folder `tuxkeys` inside the archive; only that is taken."""
    fresh, old = folder + ".new", folder + ".old"
    for path in (fresh, old):
        shutil.rmtree(path, ignore_errors=True)
    with tarfile.open(fileobj=io.BytesIO(content), mode="r:gz") as archive:
        for member in archive:
            path = os.path.normpath(member.name).split(os.sep)
            if member.isfile() and len(path) > 2 and path[1] == "tuxkeys" and ".." not in path:
                place = os.path.join(fresh, *path[2:])
                os.makedirs(os.path.dirname(place), exist_ok=True)
                with open(place, "wb") as file:
                    shutil.copyfileobj(archive.extractfile(member), file)
    if not os.path.exists(os.path.join(fresh, "app.py")):
        raise Damaged
    os.replace(folder, old)
    os.replace(fresh, folder)
    shutil.rmtree(old, ignore_errors=True)


def share(progress):
    """Turns pieces of a download into a number from 0 to 1, told once for each hundredth: (tell, sized) for fetch()."""
    whole, had, told = [0], [0], [-1]

    def tell(more):
        had[0] += more
        if whole[0] and int(100 * had[0] / whole[0]) != told[0]:
            told[0] = min(100, int(100 * had[0] / whole[0]))
            progress(told[0] / 100)
    return tell, lambda size: whole.__setitem__(0, size)


def package(version, kind, progress=lambda share: None):
    """The file of that release, whole and with the right sum: (name, content)."""
    found = newest(fetch(f"{RELEASES}/download/v{version}/SHA256SUMS", 1 << 16, "sha256", None).decode(), kind)
    if not found or found[0] != version:
        raise Damaged
    tell, sized = share(progress)
    return found[1], fetch(f"{RELEASES}/download/v{version}/{found[1]}", LARGEST, "sha256", found[2], tell, sized=sized)


def install(version):
    """As root, in a folder nobody else can touch. The download is told in lines, for the bar in the window of whoever asked."""
    if not re.fullmatch(r"[0-9]+(\.[0-9]+){1,3}", version) or numbers(version) <= numbers(__version__):
        return 2
    kind = kind_of()
    if kind not in ("deb", "rpm"):
        return 2
    with tempfile.TemporaryDirectory(prefix="tuxkeys-") as folder:
        name, content = package(version, kind, lambda part: print(f"{PART}{part:.2f}", flush=True))
        path = os.path.join(folder, name)
        with open(path, "wb") as file:
            file.write(content)
        if os.path.exists(OSTREE):
            command = ["rpm-ostree", "uninstall", "tuxkeys", "--install", path]
        elif kind == "deb":
            command = ["apt-get", "install", "-y", path]
        elif shutil.which("zypper"):
            command = ["zypper", "--non-interactive", "install", "--allow-unsigned-rpm", path]
        else:
            command = ["dnf", "install", "-y", path]
        return subprocess.run(command, env={**os.environ, "DEBIAN_FRONTEND": "noninteractive"}, check=False).returncode


class Updater:
    """One state at a time, always changed in the main loop: None, looking, downloading, latest, ready, installing, failed
    or other (somebody else updates this copy). `progress` goes from 0 to 1 while something is downloaded, or is None. `idle()` tells whether nothing of ours is on the screen: only then a
    new version comes in by itself. `notify(version)` asks, `restart()` starts the new version."""

    def __init__(self, config, idle, notify, restart):
        self.config, self._idle, self._notify, self._restart = config, idle, notify, restart
        self.state, self.version, self.progress, self.watch, self._content, self._quiet, self._waiting = None, None, None, None, None, 0, False

    def start(self):
        GLib.timeout_add_seconds(40, lambda: self.look() and False)
        GLib.timeout_add_seconds(3600, lambda: self.look() or True)

    def _set(self, state, progress=None, version=None):
        self.state, self.progress, self.version = state, progress, version or self.version
        if self.watch:
            self.watch()

    def look(self, asked=False):
        """Every few hours, or when somebody touches the button."""
        if self.state in ("looking", "downloading", "installing") or self.version and not asked:
            return
        if asked or self.config["updates"] and abs(time.time() - self.config["update_checked"]) > EVERY:
            self._set("looking")
            threading.Thread(target=lambda: GLib.idle_add(self._found, asked, *self._look()), daemon=True).start()

    def _look(self):
        """In the background: (state, version, what to put in the home folder)."""
        try:
            kind = kind_of()
            if not kind or kind != "home" and not os.path.exists(HELPER):
                return "other", None, None
            where = RELEASES + "/latest/download/SHA256SUMS"
            if self.config.get("test_builds"):  # the person asked for test builds: the newest release of all, stable or not
                tag = newest_tag(fetch(LISTING, 1 << 21, "sha256", None).decode())
                where = f"{RELEASES}/download/v{tag}/SHA256SUMS" if tag else where
            found = newest(fetch(where, 1 << 16, "sha256", None).decode(), kind)
            if not found:
                return "failed", None, None
            if numbers(found[0]) <= numbers(__version__):
                return "latest", None, None
            if kind != "home":
                return "ready", found[0], None
            self._tell("downloading", 0, found[0])
            return "ready", found[0], package(found[0], kind, lambda part: self._tell("downloading", part))[1]
        except (OSError, ValueError, Damaged):
            return "failed", None, None

    def _tell(self, *what):
        """From a thread to the main loop."""
        GLib.idle_add(lambda: self._set(*what) and False)

    def _found(self, asked, state, version, content):
        self.version, self._content = version, content
        if state == "failed":
            self.config.change(update_checked=int(time.time()) - EVERY + 3600)  # no internet now: again in an hour
        elif state != "ready":
            self.config.change(update_checked=int(time.time()))
        self._set(state)
        if state == "ready" and content and self.config["updates"] and not self._waiting:
            self._waiting, self._quiet = True, 0
            GLib.timeout_add_seconds(5, self._wait)
        elif state == "ready" and not content and not asked:
            self.config.change(update_checked=int(time.time()))  # asked every few hours, not at each start
            self._notify(version)

    def _wait(self):
        """Never in the middle of a game or of a sentence: after the keyboard and the gamepad have been closed for a while."""
        self._waiting = self.state == "ready" and bool(self._content) and self.config["updates"]
        if self._waiting:
            self._quiet = self._quiet + 1 if self._idle() else 0
            if self._quiet < QUIET:
                return True
            self._waiting = False
            self.install()
        return False

    def install(self):
        """For a package, the system shows its own dialog for the password."""
        if self.state != "ready":
            return
        self._set("installing")

        def work():
            try:
                if self._content:
                    replace_home(self._content, HERE)
                    worked = True
                else:
                    with subprocess.Popen(["pkexec", HELPER, self.version], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace") as helper:
                        for line in helper.stdout:
                            if re.fullmatch(PART + r"[01]\.\d\d", line.strip()):
                                part = float(line[len(PART):])
                                self._tell("installing", part if part < 1 else None)
                    worked = helper.returncode == 0
            except (OSError, Damaged, tarfile.TarError):
                worked = False
            GLib.idle_add(self._installed, worked)
        threading.Thread(target=work, daemon=True).start()

    def _installed(self, worked):
        home, self._content = bool(self._content), None
        if not worked:
            self._set("failed" if home else "ready")  # a password that was not given can be given later
            self.version = None if home else self.version
            return
        self.version = None
        self._set("latest")
        if home or not os.path.exists(OSTREE):  # there it comes with the next start of the computer
            self._restart()

    def finish(self):
        """The keyboard was never closed, but the session ends: the next start is already the new version."""
        if self.state == "ready" and self._content and self.config["updates"]:
            try:
                replace_home(self._content, HERE)
            except (OSError, Damaged, tarfile.TarError):
                pass
