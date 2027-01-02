"""One running keyboard per session; `tuxkeys toggle` talks to it over D-Bus."""
import os
import shutil
import subprocess
import sys
import threading
import time

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from . import APP_ID, __version__, layouts  # noqa: E402
from .arrange import Arranger  # noqa: E402
from .board import Board  # noqa: E402
from .config import Config  # noqa: E402
from .fields import Fields  # noqa: E402
from .focus import FocusWatcher  # noqa: E402
from .i18n import _  # noqa: E402
from .lift import Lift  # noqa: E402
from .rival import PlasmaKeyboard  # noqa: E402
from .loginbar import LoginBar  # noqa: E402
from .tray import Tray  # noqa: E402
from .update import Updater  # noqa: E402
from .settings import SettingsWindow  # noqa: E402
from .uinput import UInputError, VirtualGamepad, VirtualKeyboard, VirtualMouse, VirtualTouchpad  # noqa: E402
from .window import ACCENTS, KeyboardWindow  # noqa: E402

STARTS_BEFORE_ASKING = 20
AUTOSTART = """[Desktop Entry]
Type=Application
Name=TuxKeys
Exec={command} --background
Icon={id}
NoDisplay=true
"""


class Device:
    """The virtual keyboard, or nothing while this user may not create one."""
    kind = VirtualKeyboard

    def __init__(self, connect=True):
        self._keyboard = None
        if connect:
            self.connect()

    def connect(self):
        if not self._keyboard:
            try:
                self._keyboard = self.kind()
            except UInputError:
                pass
        return self.ready

    @property
    def ready(self):
        return self._keyboard is not None

    def press(self, code):
        if self._keyboard:
            self._keyboard.press(code)

    def release(self, code):
        if self._keyboard:
            self._keyboard.release(code)

    def release_all(self):
        if self._keyboard:
            self._keyboard.release_all()

    def close(self):
        if self._keyboard:
            self._keyboard.close()


class Mouse(Device):
    """The virtual mouse exists only once the touchpad is used: a computer without one hides the pointer."""
    kind = VirtualMouse
    # GNOME hides the pointer at each touch on the screen, and the first event of a mouse only brings it back.
    shy = "gnome" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower() and os.environ.get("XDG_SESSION_TYPE") != "x11"

    def wake(self):
        """Before the mouse does anything and once the fingers leave, so that the pointer is there."""
        if self._keyboard and self.shy:
            self._keyboard.nudge()

    def press(self, code):
        self.wake()
        super().press(code)

    def move(self, dx, dy):
        if self._keyboard:
            self.wake()
            self._keyboard.move(dx, dy)

    def wheel(self, units, sideways=False):
        if self._keyboard:
            self.wake()
            self._keyboard.wheel(units, sideways)


class Touchpad(Device):
    kind = VirtualTouchpad

    def __init__(self, mouse, connect=True):
        self._mouse = mouse
        super().__init__(connect)

    def touch(self, points):
        if self._keyboard:
            self._mouse.wake()
            self._keyboard.touch(points)


class GamepadDevice(Device):
    """Made when the gamepad is first opened, and kept: games lose a controller that comes and goes."""

    def __init__(self, shake):
        self._shake = shake
        super().__init__(connect=False)

    def kind(self):
        return VirtualGamepad(rumble=lambda strong, weak: GLib.idle_add(lambda: self._shake(strong, weak) and False))

    def stick(self, name, x, y):
        if self._keyboard:
            self._keyboard.stick(name, x, y)

    def hat(self, x, y):
        if self._keyboard:
            self._keyboard.hat(x, y)


class App(Gtk.Application):
    WEBSITE = "https://ramosbiro.github.io/tuxkeys/"
    CODE = "https://github.com/ramosbiro/tuxkeys"

    def __init__(self, layout=None, unique=True):
        flags = Gio.ApplicationFlags.HANDLES_COMMAND_LINE
        super().__init__(application_id=APP_ID, flags=flags if unique else flags | Gio.ApplicationFlags.NON_UNIQUE)
        self.fixed_layout, self.window, self.device, self.mouse, self.touchpad, self.gamepad, self.settings = layout, None, None, None, None, None, None
        self._from_keyboard, self._opened = False, 0
        self.joystick, self.playing = None, False  # the gamepad on the screen; it waits while its player types

    def do_startup(self):
        Gtk.Application.do_startup(self)
        Gtk.Settings.get_default().set_property("gtk-theme-name", "Adwaita")  # built into GTK: the same base everywhere
        self.config, self.device, self.mouse = Config(), Device(), Mouse(connect=False)
        self.touchpad = Touchpad(self.mouse, connect=False)
        self.gamepad = GamepadDevice(lambda strong, weak: self.joystick and self.joystick.shake(strong, weak))
        source = layouts.Fixed(self.fixed_layout) if self.fixed_layout else layouts.detect()
        self.arranger, self.lift = Arranger(self), Lift(self)
        self.watcher = FocusWatcher(self._field_focused, lambda field: self.logins.leaving(field))
        self.window = KeyboardWindow(self, Board(self.device), source, self.config)
        self.logins = LoginBar(self, self.window, self.watcher, ACCENTS)
        self.window.logins = self.logins
        self.set_logins(self.config["logins"], remember=False)
        self.rival = PlasmaKeyboard(self.config)
        self.rival.resume()  # in case the last run ended badly
        self.fields, self._leaving = Fields(self, self.config), 0
        if self.auto_show:
            self.set_auto_show(True, remember=False)
            if not self.fields.on:
                self.rival.pause()
        self.tray = Tray(self.toggle, self._tray_menu)
        if self.config["tray"]:
            self.set_tray(True, remember=False)
        if not source.watch(self.window.refresh_layout):
            GLib.timeout_add(700, self.window.refresh_layout)
        fitted = Gio.SimpleAction.new("fitted", GLib.VariantType.new("s"))
        fitted.connect("activate", lambda _a, value: (setattr(self.arranger, "fitted", value.unpack()), self.joystick and self.joystick.area.queue_draw()))
        self.add_action(fitted)
        free = Gio.SimpleAction.new("free", GLib.VariantType.new("s"))
        free.connect("activate", lambda _a, value: self.window.set_free(int(value.unpack())))
        self.add_action(free)
        front = Gio.SimpleAction.new("front", GLib.VariantType.new("s"))
        front.connect("activate", lambda _a, value: self.fields.front(value.unpack()))
        self.add_action(front)
        for name in ("donate", "donate-later"):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda a, _p: (self.withdraw_notification("donate"), a.get_name() == "donate" and self.donate()))
            self.add_action(action)
        self.updater = Updater(self.config, self._unused, self._update_ready, self._restart)
        install = Gio.SimpleAction.new("update", None)
        install.connect("activate", lambda _a, _p: (self.withdraw_notification("update"), self.updater.install()))
        self.add_action(install)
        self.updater.start()
        if not getattr(self, "covers_screen", False):
            GLib.timeout_add_seconds(20, self._game_mode_service)
        if self.config["version"] != __version__:
            if self.config["version"] or self.config["starts"]:  # not on the first day
                GLib.timeout_add_seconds(2, self._updated)
            self.config.change(version=__version__)
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, 15, self.quit)
        self.hold()

    def do_command_line(self, command_line):
        words = command_line.get_arguments()[1:]
        command = next((w for w in words if not w.startswith("-")), None)
        if command == "quit":
            self.quit()
        elif command == "hide":
            self.window.hide()
        elif command == "toggle":
            self.toggle()
        elif command == "settings":
            self.show()
            self.open_settings()
        elif command == "gamepad":
            self.toggle_joystick()
        elif "--background" not in words:
            self.show()
        return 0

    def toggle(self):
        self.window.hide() if self.window.get_visible() else self.show()

    def toggle_joystick(self):
        if self.joystick and self.joystick.get_visible():
            self.close_joystick(back=False)
        else:
            self.open_joystick()

    def _game_mode_service(self):
        """Where there is a game mode of Steam, the service that brings TuxKeys there is put in place (gamemode.py)."""
        command = shutil.which("tuxkeys") or os.path.expanduser("~/.local/bin/tuxkeys")
        if os.path.isfile(command) and os.access(command, os.X_OK):
            from . import gamemode
            threading.Thread(target=gamemode.install_service, args=(command,), daemon=True).start()
        return False

    def show(self, again=2):
        """A desktop that is too busy to answer leaves the window open without ever drawing it: then it is opened again."""
        self.device.connect()
        if self.window.get_visible() and not self.window.drawn and time.monotonic() - self._opened > 1.5:
            self.window.hide()
        if not self.window.get_visible():
            self.window.drawn, self._opened = False, time.monotonic()
            if again:
                self.later(2000, lambda: self.window.get_visible() and not self.window.drawn and self.show(again - 1))
            if not self.fields.on:
                self.rival.pause()
            self.window.refresh_emoji()
            self.window._shown = True
            self.window.place()
            self.window.show_all()
            self.window.refresh_layout()
            self._count()
            self.window.fit()
            if not self.playing:
                self.later(1200, lambda: self.window.get_visible() and self.logins.tell())

    # ---- the gamepad -------------------------------------------------------

    def open_joystick(self):
        from .joystick import JoystickWindow
        if not self.joystick:
            self.joystick = JoystickWindow(self, self.config)
        self.device.connect()
        self.playing = False
        self._from_keyboard = self.window.get_visible()
        self.window.hide()
        self.joystick.open_pad()

    def close_joystick(self, back=True):
        """Back to the keyboard, if one came from there. From the icon, it just closes."""
        self.playing = False
        if self.joystick:
            self.joystick.close_pad()
        if back and self._from_keyboard:
            self.show()

    def settings_for_game(self):
        """The gamepad would be in front of them: it comes back when they close."""
        self.joystick.close_pad()
        self.open_settings("joystick")
        self.settings.connect("destroy", lambda _w: self.later(50, lambda: self.joystick.get_visible() or self.open_joystick()))

    def keyboard_for_game(self):
        """To type in the middle of a game. Hiding the keyboard brings the gamepad back."""
        self.joystick.close_pad()
        self.playing = True  # the keyboard must be above the full screen
        self.show()

    def keyboard_hidden(self):
        self.field_kept()
        self.fields.rest()
        if self.playing:
            self.later(50, self.open_joystick)

    def do_shutdown(self):
        if self.device:
            self.tray.stop()
            if self.joystick:
                self.joystick.pad.cancel()
            self.gamepad.close()
            self.window.clipboard.close()
            self.window.pad.cancel()
            self.arranger.restore()
            self.lift.close()
            self.fields.stop()
            self.rival.resume()
            self.mouse.close()
            self.touchpad.close()
            self.device.close()
            self.updater.finish()
        Gtk.Application.do_shutdown(self)

    # ---- opening by itself -----------------------------------------------

    @property
    def auto_show(self):
        chosen = self.config["auto_show"]
        if chosen is not None:
            return chosen
        return any(seat.get_capabilities() & Gdk.SeatCapabilities.TOUCH for seat in Gdk.Display.get_default().list_seats())

    def set_auto_show(self, active, remember=True):
        if remember:
            self.config.change(auto_show=active)
        (self.fields.start if active else self.fields.stop)()
        (self.watcher.start if active or self.config["logins"] else self.watcher.stop)()
        self._wait_from_login(active or self.config["tray"])

    def set_tray(self, active, remember=True):
        """The icon in the notification area (tray.py)."""
        if remember:
            self.config.change(tray=active)
        (self.tray.start if active else self.tray.stop)()
        self._wait_from_login(active or self.auto_show)

    def _tray_menu(self):
        return [(_("joy_keyboard"), self.toggle, self.window.get_visible()),
                (_("joystick"), self.toggle_joystick, bool(self.joystick and self.joystick.get_visible())),
                None, (_("settings"), self.open_settings, None), (_("quit"), self.quit, None)]

    def _wait_from_login(self, active):
        """Opening by itself and the icon need TuxKeys waiting in the background from the login on."""
        path = os.path.join(GLib.get_user_config_dir(), "autostart", APP_ID + ".desktop")
        try:
            if active and not os.path.exists(path):
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as file:
                    file.write(AUTOSTART.format(id=APP_ID, command=self._command()))
            elif not active and os.path.exists(path):
                os.remove(path)
        except OSError:
            pass

    @staticmethod
    def _command():
        """A copy in the home folder may not be where the desktop looks for programs."""
        path = os.path.abspath(sys.argv[0])
        return path if os.path.basename(path) == "tuxkeys" and path.startswith(os.path.expanduser("~") + os.sep) else "tuxkeys"

    def _field_focused(self, field, text):
        if self.auto_show and not self.fields.knows:  # programs that say nothing to KWin, and the other desktops
            if not field.editable:
                self.field_left()
            elif self.window.get_visible() or not (self.fields.by_itself or self.watcher.by_itself):
                self.field_touched()
        self.logins.moved(field, text)

    def field_touched(self):
        """A finger on a text field: the keyboard comes up, or stays."""
        self.field_kept()
        if self.auto_show and not (self.joystick and self.joystick.get_visible()):
            self.show()
            self.later(500, lambda: self.window.get_visible() and self.watcher.reveal())  # the window may be smaller now

    def field_kept(self):
        self._leaving += 1

    def field_left(self):
        """It goes down, unless another field follows right away. The settings keep it: what changes there is seen in it."""
        self._leaving += 1
        if self.auto_show and self.window.get_visible() and not self.playing and not self.settings:
            self.later(220, lambda turn=self._leaving: turn == self._leaving and self.window.get_visible() and self.window.hide())

    def entered(self):
        """Enter was touched. It ends the writing where there is a single line; a text or a terminal goes on."""
        if self.auto_show and not getattr(self, "covers_screen", False) and not self.playing and not self.config["game"] and not self.fields.terminal and not self.watcher.goes_on():
            self.later(120, lambda: self.window.get_visible() and self.window.hide())  # the program gets the key first

    def set_logins(self, active, remember=True):
        if remember:
            self.config.change(logins=active)
        (self.watcher.start if active or self.auto_show else self.watcher.stop)()
        if not active:
            self.logins.hidden()

    # ---- settings and links ------------------------------------------------

    def open_settings(self, page="appearance", fresh=False):
        if self.settings and fresh:
            self.settings.destroy()
        if not self.settings:
            self.settings = SettingsWindow(self, page)
            self.settings.connect("destroy", self._settings_closed)
            if self.window.get_visible():
                self.window.place()
        else:
            self.settings.open(page)
        self.later(80, lambda: self.settings and self.settings.present())  # the desktop must know first what the keyboard takes

    def _settings_closed(self, _window):
        self.settings = None
        if self.window.get_visible():
            self.window.place()

    def choose_file(self, title, chosen, pictures=False, save_as=None):
        """The file dialog of the desktop; `chosen` gets the path."""
        action, parent = Gtk.FileChooserAction.SAVE if save_as else Gtk.FileChooserAction.OPEN, self.settings
        self._dialog = dialog = Gtk.FileChooserNative.new(title, parent, action, None, None)
        if save_as:
            dialog.set_current_name(save_as)
            dialog.set_do_overwrite_confirmation(True)
        if pictures:
            only = Gtk.FileFilter()
            only.add_mime_type("image/*")
            dialog.set_filter(only)

        def done(_dialog, response):
            path, self._dialog = dialog.get_filename(), None
            if response == Gtk.ResponseType.ACCEPT and path:
                chosen(path)
        dialog.connect("response", done)
        dialog.show()

    def layouts_changed(self):
        if self.settings:
            self.settings.refresh_layouts()

    @staticmethod
    def later(milliseconds, action):
        GLib.timeout_add(milliseconds, lambda: action() and False)

    @staticmethod
    def open_link(address):
        Gio.AppInfo.launch_default_for_uri_async(address, None, None, None)

    def donate(self):
        self.open_link(self.WEBSITE + "#donate")

    def _unused(self):
        """Nothing on the screen, and nobody who only went to type something in the middle of a game."""
        return not (self.window.get_visible() or self.playing or self.settings or self.joystick and self.joystick.get_visible())

    def _update_ready(self, version):
        notice = Gio.Notification.new(_("update_ready").format(version=version))
        notice.add_button(_("update_install"), "app.update")
        notice.set_default_action("app.update")
        self.send_notification("update", notice)

    def _updated(self):
        notice = Gio.Notification.new(f"TuxKeys {__version__}")
        notice.set_body(_("update_latest"))
        self.send_notification("updated", notice)
        return False

    def _restart(self):
        """The new version takes over as soon as this one has put everything back."""
        command = [sys.argv[0], *(["gamepad"] if self.joystick and self.joystick.get_visible() else [] if self.window.get_visible() else ["--background"])]
        subprocess.Popen(["/bin/sh", "-c", 'sleep 1.5; exec "$@"', "tuxkeys", *command], start_new_session=True)
        self.quit()

    def _count(self):
        """One quiet question, once in a lifetime, only to people who really use it."""
        if not self.config["donation_seen"]:
            self.config.change(starts=self.config["starts"] + 1)
            if self.config["starts"] >= STARTS_BEFORE_ASKING:
                self.config.change(donation_seen=True)
                notice = Gio.Notification.new(_("donate_title"))
                notice.set_body(_("donate_text"))
                notice.add_button(_("donate"), "app.donate")
                notice.add_button(_("donate_no"), "app.donate-later")
                self.send_notification("donate", notice)


def doctor():
    """Everything a bug report needs."""
    from . import geometry, update, xkb
    from .window import layer_shell_available
    source = layouts.detect()
    found, current = source.read()
    device = Device()
    print(f"TuxKeys {__version__}")
    print(f"desktop      {os.environ.get('XDG_CURRENT_DESKTOP', '?')} ({os.environ.get('XDG_SESSION_TYPE', '?')}, GDK {type(Gdk.Display.get_default()).__name__})")
    print(f"layer shell  {'yes' if layer_shell_available() else 'no, using a dock window'}")
    print(f"typing       {'ready' if device.ready else 'NO ACCESS to /dev/uinput'}")
    print(f"layouts      {type(source).__name__}: " + ", ".join(("*" if i == current else "") + xkb.display_name(*p, language="en") for i, p in enumerate(found)))
    print(f"keyboard     {geometry.standard_for(found[current][0])}; {len(xkb.catalog())} layouts in the XKB database")
    print(f"updates      {update.kind_of() or 'by whoever installed it'}")
    device.close()
    return 0 if device.ready else 1
