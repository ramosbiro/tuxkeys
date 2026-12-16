"""Keeps TuxKeys up to date: once a day it reads the checksums of the latest release, whose names tell the version.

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
OSTREE = "/run/ostree-booted"
DAY, LARGEST = 86400, 40 << 20
HERE = os.path.dirname(os.path.realpath(__file__))
HELPER = os.path.join(os.path.dirname(HERE), "install-update")
_NAMES = {"deb": r"tuxkeys_([0-9.]+)_all\.deb", "rpm": r"tuxkeys-([0-9.]+)-1\.noarch\.rpm", "home": r"tuxkeys-([0-9.]+)\.tar\.gz"}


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


def package(version, kind):
    """The file of that release, whole and with the right sum: (name, content)."""
    found = newest(fetch(f"{RELEASES}/download/v{version}/SHA256SUMS", 1 << 16, "sha256", None).decode(), kind)
    if not found or found[0] != version:
        raise Damaged
    return found[1], fetch(f"{RELEASES}/download/v{version}/{found[1]}", LARGEST, "sha256", found[2])


def install(version):
    """As root, in a folder nobody else can touch."""
    if not re.fullmatch(r"[0-9]+(\.[0-9]+){1,3}", version) or numbers(version) <= numbers(__version__):
        return 2
    kind = kind_of()
    if kind not in ("deb", "rpm"):
        return 2
    with tempfile.TemporaryDirectory(prefix="tuxkeys-") as folder:
        name, content = package(version, kind)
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
    """`ready(version)` is called in the main loop when a package waits for the password, `restart()` when the new version is in place."""

    def __init__(self, config, ready, restart):
        self.config, self._ready, self._restart, self._version, self._busy = config, ready, restart, None, False

    def start(self):
        GLib.timeout_add_seconds(40, lambda: self.look() and False)
        GLib.timeout_add_seconds(3600, lambda: self.look() or True)

    def look(self):
        if self.config["updates"] and not self._busy and abs(time.time() - self.config["update_checked"]) > DAY:
            self._busy = True
            self.config.change(update_checked=int(time.time()))
            threading.Thread(target=self._look, daemon=True).start()

    def _look(self):
        try:
            kind = kind_of()
            found = kind and newest(fetch(RELEASES + "/latest/download/SHA256SUMS", 1 << 16, "sha256", None).decode(), kind)
            if found and numbers(found[0]) > numbers(__version__):
                if kind == "home":
                    replace_home(package(found[0], kind)[1], HERE)
                    GLib.idle_add(lambda: self._restart() and False)
                elif os.path.exists(HELPER):
                    self._version = found[0]
                    GLib.idle_add(lambda: self._ready(found[0]) and False)
        except (OSError, ValueError, Damaged, tarfile.TarError):
            pass  # no internet today: tomorrow, then
        self._busy = False

    def install(self):
        """After the person agrees. The system shows its own dialog for the password."""
        if not self._version or self._busy:
            return
        self._busy = True

        def work():
            try:
                worked = subprocess.run(["pkexec", HELPER, self._version], capture_output=True, check=False).returncode == 0
            except OSError:
                worked = False
            self._busy = False
            if worked:
                self._version = None
                if not os.path.exists(OSTREE):  # there it comes with the next start of the computer
                    GLib.idle_add(lambda: self._restart() and False)
        threading.Thread(target=work, daemon=True).start()
