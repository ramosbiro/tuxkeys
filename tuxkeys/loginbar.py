"""Logins in the bar of the keyboard: the accounts of the site when a field is touched, and the question whether a new
one should be kept. What to do is decided in logins.py; here it is asked, drawn as chips and typed."""
import time
import unicodedata
from collections import namedtuple

from . import browsers
from .accounts import NoKeyring
from .focus import ELSEWHERE
from .i18n import _
from .logins import LoginWatcher, asks_for_login, here, site, verdict

Chip = namedtuple("Chip", "text icon action")
HIDDEN = "••••••"
QUIET, SETTLE = 250, 1200     # ms without keys before counting; before asking, for pages with a second password field
FRESH = 20                    # seconds
PATIENCE = 45000              # ms for the question to be answered
MOVES = ("LEFT", "RIGHT", "UP", "DOWN", "HOME", "END", "PAGEUP", "PAGEDOWN", "DELETE", "INSERT")
QUIETLY = ("LEFTSHIFT", "RIGHTSHIFT", "RIGHTALT", "LEFTCTRL", "RIGHTCTRL", "LEFTALT", "LEFTMETA", "CAPSLOCK", "TAB", "ESC")


class LoginBar:
    def __init__(self, app, keyboard, focus, accents):
        self.app, self.keyboard, self.focus, self._accents = app, keyboard, focus, accents
        self.watcher, self.title, self.chips = LoginWatcher(), "", []
        self._read = 0
        self._known, self._turn, self._dead, self._waiting, self._follow, self._asking = None, 0, "", None, None, 0

    @property
    def active(self):
        return self.app.config["logins"]

    def forget(self):
        """The keyring was changed somewhere else."""
        self._known = None

    def accounts(self):
        """Read again after a while: other programs use the same keyring."""
        if self._known is None or time.monotonic() - self._read > FRESH:
            try:
                self._known, self._read = self.keyboard.accounts.list(), time.monotonic()
            except NoKeyring:
                return []
        return self._known

    def tell(self):
        """Once, to who has a browser that needs the option of the settings: they would never find out otherwise."""
        config = self.app.config
        if self.active and not (config["logins_told"] or config["logins_browsers"] or self.chips) and any(browsers.found()):
            config.change(logins_told=True)
            self._question(_("logins_on"), [Chip(_("settings"), "check", lambda: self.app.open_settings("accounts")), Chip(_("login_not_now"), "", lambda: None)])

    # ---- the focus and the keys ------------------------------------------

    def leaving(self, field):
        """Asked before the focus goes: is the text of this field worth reading?"""
        return self.active and asks_for_login(field, here(self.accounts(), field.place))

    def moved(self, field, left_text):
        if not self.active:
            return
        self._keep(self.watcher.moved(field, left_text))
        self._dead = ""
        if field.secret and not self.watcher.login(field.place)[0]:
            self.watcher.know(field.place, self.focus.text_before())
        follow = self._follow
        if field.editable:  # between one field and the next, nothing has the focus for a moment
            self._follow = None
        if follow and field.secret and follow.place == field.place:
            self.app.later(60, lambda: self._fill(follow, True))
        elif not self.title:
            self._suggest(field)

    def _suggest(self, field):
        mine = here(self.accounts(), field.place)
        chips = []
        if field.secret:
            login = self.watcher.login(field.place)[0]
            chips = [Chip(f"{HIDDEN}  {one.login}".strip(), "key", lambda o=one: self._fill(o, True)) for one in sorted(mine, key=lambda one: one.login != login)]
        elif asks_for_login(field, mine):
            chips = [Chip(one.login, "key", lambda o=one: self._fill(o, False)) for one in mine if one.login]
        self._show("", chips)

    def key(self, name, shown, wanted):
        """Every key touched while a password field has the focus."""
        if not self.active or not self.focus.field.secret:
            return
        if set(wanted) & {"LEFTCTRL", "RIGHTCTRL", "LEFTALT", "LEFTMETA"}:
            if name not in QUIETLY:
                (self.watcher.selected if shown[0].lower() == "a" and "LEFTCTRL" in wanted else self.watcher.lost)()
        elif name == "BACKSPACE":
            self.watcher.erased()
        elif name in ("ENTER", "KPENTER"):
            self._keep(self.watcher.finish())
        elif name in MOVES:
            self.watcher.lost()
        elif shown[3]:
            self._dead = shown[0]
            return
        elif shown[0]:
            letter = unicodedata.normalize("NFC", shown[0] + self._accents.get(self._dead, ""))
            self.watcher.typed(letter)
            if len(letter) != len(shown[0]):
                self.watcher.lost()  # this letter takes no such accent: who knows what came out
        self._dead = ""
        if self.chips and not self.title:
            self._show("", [])
        self._turn += 1
        self.app.later(QUIET, lambda turn=self._turn: turn == self._turn and self.focus.field.secret and self.watcher.counted(self.focus.length()))

    # ---- keeping ---------------------------------------------------------

    def _keep(self, candidate):
        if candidate and candidate.place not in self.app.config["logins_never"]:
            self._waiting = candidate
            self.app.later(SETTLE, self._ask)

    def _ask(self):
        if not self._waiting:
            return
        if self.focus.field.secret and self.focus.field.place == self._waiting.place and self.watcher.has_secret:
            self.app.later(SETTLE, self._ask)  # typing it a second time
            return
        candidate, self._waiting = self._waiting, None
        keyring = self.keyboard.accounts
        try:
            decision = verdict(candidate, self.accounts(), keyring.password)
        except NoKeyring:
            decision = ("ask", None)
        if not decision:
            return
        place = site(candidate.place)
        dismiss = [Chip(_("login_not_now"), "", lambda: None), Chip(_("login_never"), "", lambda: self.app.config.change(logins_never=[*self.app.config["logins_never"], candidate.place]))]
        if decision[0] == "ask":
            self._question(_("login_ask").format(login=candidate.login or HIDDEN, site=place),
                           [Chip(_("joy_save"), "check", lambda: self._store(keyring.add, place, candidate.login, candidate.password, candidate.place, candidate.key)), *dismiss])
        elif len(decision[1]) == 1:
            one = decision[1][0]
            self._question(_("login_update").format(login=one.login or place),
                           [Chip(_("login_change"), "check", lambda: self._store(keyring.change, one, one.login, candidate.password)), dismiss[0]])
        else:  # the page did not say whose password it is
            self._question(_("login_update").format(login=place),
                           [*(Chip(one.login, "check", lambda o=one: self._store(keyring.change, o, o.login, candidate.password)) for one in decision[1][:3]), dismiss[0]])

    def _question(self, title, chips):
        self._asking += 1
        self._show(title, chips)
        self.app.later(PATIENCE, lambda turn=self._asking: turn == self._asking and self.title and self._answered())

    def _answered(self):
        self._show("", [])
        self._suggest(self.focus.field)

    def _store(self, action, *arguments):
        try:
            action(*arguments)
        except NoKeyring:
            self.keyboard.tell(_("account_no_keyring"))
        self.forget()
        if self.app.settings:
            self.app.settings.refresh_accounts()

    # ---- filling ---------------------------------------------------------

    def _fill(self, account, secret):
        """Only into the field that was touched, if it still has the focus, at the address the account belongs to."""
        field = self.focus.field
        try:
            text = self.keyboard.accounts.password(account) if secret else account.login
        except NoKeyring:
            self.keyboard.tell(_("account_no_keyring"))
            return
        self._write(field, account, secret, text, 8)

    def _write(self, field, account, secret, text, tries):
        if field.secret != secret or field.place != account.place or not self.focus.still(field):
            if tries and field.place == account.place:  # a window of the keyring may be closing: the focus comes back
                self.app.later(250, lambda: self._write(field, account, secret, text, tries - 1))
            else:
                self._show("", [])
            return
        if self.focus.length():
            self.keyboard.select_all()
        if not self.keyboard.write_keys(text):
            self.keyboard.tell(_("account_layout"))  # nothing secret is ever pasted: the clipboard has a history
            return
        self._show("", [])
        self.watcher.know(account.place, account.login)
        if secret:
            self.watcher.filled(text)
        if not secret:
            self._follow = account
            self.app.later(len(text) * 8 + 200, lambda: self.focus.still(field) and self.focus.to_password())
            self.app.later(3000, lambda: setattr(self, "_follow", None))

    # ---- the bar ---------------------------------------------------------

    def _show(self, title, chips):
        if (title, chips) != (self.title, self.chips):
            self.title, self.chips = title, chips
            self.keyboard.bar_changed()

    def touch(self, index):
        chip = self.chips[index]
        if not self.title:
            chip.action()
            return
        self._answered()
        self.app.later(30, chip.action)  # drawn first: the keyring may take its time, or ask for its own password

    def hidden(self):
        self._show("", [])
        self._waiting = self._follow = None
        self.watcher.moved(ELSEWHERE)
