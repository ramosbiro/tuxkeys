import argparse
import os
import sys

from . import __version__


def _use_x11_when_needed():
    """Layer shell is how a panel lives on Wayland. GNOME does not have it, so there
    the keyboard runs through XWayland, whose dock windows stay on top and unfocused."""
    if not os.environ.get("WAYLAND_DISPLAY") or os.environ.get("GDK_BACKEND"):
        return
    if "GNOME" not in os.environ.get("XDG_CURRENT_DESKTOP", "").upper():
        import gi
        gi.require_version("Gdk", "3.0")
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk  # noqa: F401  (opens the display)
        from .window import layer_shell_available
        if layer_shell_available():
            return
    if os.environ.get("DISPLAY"):
        os.environ["GDK_BACKEND"] = "x11"
        os.execv(sys.executable, [sys.executable] + sys.orig_argv[1:])


def main():
    parser = argparse.ArgumentParser(prog="tuxkeys", description="A full on-screen keyboard for Linux.")
    parser.add_argument("command", nargs="?", choices=("show", "hide", "toggle", "settings", "gamepad", "quit", "doctor", "gamemode", "gamemode-run", "gamemode-restore"), default="show", help="what to do (default: show)")
    parser.add_argument("--background", action="store_true", help="start hidden and wait")
    parser.add_argument("--layout", metavar="NAME", help="draw this layout, e.g. br or us:dvorak, instead of following the desktop")
    parser.add_argument("--version", action="version", version=f"TuxKeys {__version__}")
    options = parser.parse_args()
    if options.command == "gamemode":  # the user service: waits for the game mode of Steam
        from . import gamemode
        return gamemode.supervise()
    if options.command == "gamemode-restore":
        from . import gamemode
        return gamemode.restore()
    in_gamescope = bool(os.environ.get("GAMESCOPE_WAYLAND_DISPLAY"))
    if options.command == "gamemode-run" or options.command == "settings" and in_gamescope:
        os.environ.pop("LD_PRELOAD", None)
        os.environ.pop("WAYLAND_DISPLAY", None)
        os.environ["GDK_BACKEND"] = "x11"
        if options.command == "settings":
            os.environ.setdefault("GDK_SCALE", "2")
        import gi
        gi.require_version("Gdk", "3.0")
        gi.require_version("Gtk", "3.0")
        from . import gamemode
        return gamemode.run() if options.command == "gamemode-run" else gamemode.settings()
    _use_x11_when_needed()
    from .app import App, doctor
    if options.command == "doctor":
        return doctor()
    words = [w for w in (options.command, "--background" if options.background else "") if w]
    return App(options.layout, unique=not options.layout).run([sys.argv[0]] + words)


if __name__ == "__main__":
    sys.exit(main())
