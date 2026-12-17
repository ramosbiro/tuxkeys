"""Decides when to offer a login and when to ask whether one should be kept. It knows nothing of windows or keyrings.

A password is followed only while it is typed on this keyboard in a password field, stays in memory until the question
is answered, and is checked against the length of the field: when both do not agree, nothing is asked."""
import re
import time
import unicodedata
from collections import namedtuple

Candidate = namedtuple("Candidate", "place login key password")
MEMORY = 300      # seconds a user name is remembered, for sites that ask for it on one page and for the password on the next
_LOGIN = re.compile(r"e-?mail|user|usu[a-z]*rio|login|log-in|signin|account|conta\b|cuenta|identifi|cpf|cnpj|matricula|documento|phone|telefone|celular|telefono|mobile|\btel\b|apelido|nickname")
_NOT = re.compile(r"search|busca|pesquis|buscar|captcha|newsletter|comment|coment|subject|assunto|\bq\b")


def plain(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c))


def asks_for_login(field, accounts=()):
    """Is this where one says who one is? The field used the last time always is."""
    if not field.editable or field.secret:
        return False
    if field.key and field.key in [account.key for account in accounts]:
        return True
    words = plain(field.hint)
    return bool(_LOGIN.search(words)) and not _NOT.search(words)


def site(place):
    """For people: shop.example instead of https://shop.example."""
    return re.sub(r"^https?://(www\.)?", "", place)


def address(written):
    """What somebody wrote by hand, as a place: shop.example and https://shop.example/login are https://shop.example.
    Empty for a plain name, such as E-mail."""
    found = re.fullmatch(r"(https?://)?((?:[\w-]+\.)+[^\W\d_][\w-]+|localhost|[\d.]+)(:\d+)?(/.*)?", written.strip().lower())
    return f"{found[1] or 'https://'}{found[2]}{found[3] or ''}" if found else ""


def here(accounts, place):
    """The accounts of exactly this address. One kept on https is never offered on http."""
    return [account for account in accounts if place and account.place == place]


class LoginWatcher:
    def __init__(self, clock=time.monotonic):
        self._clock, self._user, self._secret, self._field, self._good, self._next = clock, None, "", None, True, False

    # ---- what happens ----------------------------------------------------

    def moved(self, field, left_text=""):
        """Another field has the focus; `left_text` is what the one before had. Returns a Candidate when a password was left behind."""
        before, done = self._field, self.finish()
        if before and before.editable and not before.secret and left_text:
            self._user = (before.place, left_text, before.key, self._clock())
        self._field, self._secret, self._good, self._next = field, "", True, False
        return done

    def typed(self, text):
        if self._field and self._field.secret:
            self._secret, self._next = text if self._next else self._secret + text, False

    def filled(self, text):
        """Typed by us from the keyring. Somebody may still correct it."""
        self._secret, self._good, self._next = text, True, False

    def erased(self):
        if self._field and self._field.secret:
            self._secret, self._next = "" if self._next else self._secret[:-1], False

    def selected(self):
        """Ctrl+A: what comes next replaces everything."""
        self._next = True

    def lost(self):
        """The cursor moved, or something was pasted: nobody knows what the password is."""
        self._good = False

    def counted(self, length):
        """What the field says it has."""
        if length == 0:
            self._secret, self._good = "", True
        elif length is not None and length != len(self._secret):
            self._good = False

    # ---- what is known ---------------------------------------------------

    @property
    def has_secret(self):
        return bool(self._secret)

    def login(self, place):
        if self._user and self._user[0] == place and self._clock() - self._user[3] < MEMORY:
            return self._user[1], self._user[2]
        return "", ""

    def know(self, place, login):
        """Found in the page, or filled in by us."""
        if login and not self.login(place)[0]:
            self._user = (place, login, "", self._clock())

    def finish(self):
        """Enter, or the field was left: what there is to keep, once."""
        field, secret, good = self._field, self._secret, self._good
        self._secret = ""
        if not (field and field.secret and field.place and secret and good):
            return None
        login, key = self.login(field.place)
        if field.place.lower() == "tuxkeys":
            return None  # our own settings, where the accounts are edited
        if not login and not field.place.startswith("http"):
            return None  # a window of the system: the password of the administrator, of the keyring, of the Wi-Fi
        return Candidate(field.place, login, key, secret)


def verdict(candidate, accounts, password):
    """("ask", None), ("update", [accounts]) or None. `password(account)` reads one from the keyring."""
    mine = here(accounts, candidate.place)
    same = [account for account in mine if account.login == candidate.login] if candidate.login else mine
    if any(password(account) == candidate.password for account in same):
        return None
    return ("update", same) if same else ("ask", None)
