import unittest

from tuxkeys.accounts import Account
from tuxkeys.focus import ELSEWHERE, Field, origin
from tuxkeys.logins import Candidate, LoginWatcher, address, asks_for_login, here, site, verdict

SHOP = "https://shop.example"
USER = Field(True, False, SHOP, "email", "email text E-mail ou CPF")
SECRET = Field(True, True, SHOP, "senha", "senha password Senha")


def kept(login, place=SHOP, key="email"):
    return Account("/1/" + login, site(place), login, place, key)


class OriginTest(unittest.TestCase):
    def test_addresses(self):
        self.assertEqual(origin("https://Shop.Example/login?next=/a#b"), SHOP)
        self.assertEqual(origin("http://127.0.0.1:8801/x"), "http://127.0.0.1:8801")
        self.assertEqual(origin("https://shop.example@evil.example/"), "https://evil.example")
        for nothing in ("", None, "file:///home/a.html", "chrome://settings", "about:blank", "data:text/html,x"):
            self.assertEqual(origin(nothing), "")

    def test_written_by_hand(self):
        for written in ("shop.example", " https://Shop.example/login?x=1", "shop.example/"):
            self.assertEqual(address(written), SHOP)
        self.assertEqual(address("http://192.168.0.1:8080"), "http://192.168.0.1:8080")
        for name in ("E-mail", "Steam", "My bank", "ana@example.com"):
            self.assertEqual(address(name), "", name)

    def test_only_at_the_same_address(self):
        one = kept("ana")
        self.assertEqual(here([one], SHOP), [one])
        for other in ("http://shop.example", "https://shop.example.evil.example", "https://shop-example.com", "https://login.shop.example", ""):
            self.assertEqual(here([one], other), [])


class FieldTest(unittest.TestCase):
    def test_which_fields_ask_who_you_are(self):
        for hint in ("email text E-mail ou CPF", "username", "Usuário", "login", "identifier email Email or phone", "Número da conta", "txtCPF"):
            self.assertTrue(asks_for_login(USER._replace(key="x", hint=hint)), hint)
        for hint in ("q Buscar produtos", "comment Comentário", "name Nome completo", "newsletter email", ""):
            self.assertFalse(asks_for_login(USER._replace(key="x", hint=hint)), hint)
        self.assertTrue(asks_for_login(USER._replace(key="fld_7", hint=""), [kept("ana", key="fld_7")]))
        self.assertFalse(asks_for_login(SECRET))


class WatcherTest(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.watcher = LoginWatcher(lambda: self.now)

    def type(self, text):
        for letter in text:
            self.watcher.typed(letter)

    def test_login_and_password(self):
        self.watcher.moved(USER)
        self.assertIsNone(self.watcher.moved(SECRET, "ana@example.com"))
        self.type("s3nhx")
        self.watcher.erased()
        self.type("a")
        self.watcher.counted(5)
        self.assertEqual(self.watcher.finish(), Candidate(SHOP, "ana@example.com", "email", "s3nha"))
        self.assertIsNone(self.watcher.finish())                         # asked once
        self.assertIsNone(self.watcher.moved(ELSEWHERE))

    def test_leaving_the_field_is_enough(self):
        self.watcher.moved(SECRET)
        self.type("abc")
        self.assertEqual(self.watcher.moved(ELSEWHERE).password, "abc")

    def test_two_pages(self):
        self.watcher.moved(USER)
        self.watcher.moved(ELSEWHERE, "ana")
        self.watcher.moved(SECRET)
        self.type("x")
        self.assertEqual(self.watcher.finish().login, "ana")
        self.now = 1000
        self.assertEqual(self.watcher.login(SHOP), ("", ""))

    def test_another_site_is_another_story(self):
        self.watcher.moved(USER)
        self.watcher.moved(SECRET._replace(place="https://other.example"), "ana")
        self.type("x")
        self.assertEqual(self.watcher.finish().login, "")

    def test_nothing_is_kept_when_in_doubt(self):
        for doubt in (self.watcher.lost, lambda: self.watcher.counted(9)):
            self.watcher.moved(SECRET)
            self.type("abc")
            doubt()
            self.assertIsNone(self.watcher.finish())
        self.watcher.moved(USER)
        self.type("not a password")
        self.assertIsNone(self.watcher.finish())

    def test_filled_and_then_corrected(self):
        watcher = LoginWatcher()
        watcher.moved(USER)
        watcher.moved(SECRET, "ana")
        watcher.filled("old1")
        watcher.counted(4)
        watcher.erased()
        watcher.typed("2")
        self.assertEqual(watcher.finish().password, "old2")

    def test_passwords_of_the_system_are_left_alone(self):
        for place, login, kept in (("ksecretd", "", False), ("polkit-kde-authentication-agent-1", "", False), ("tuxkeys", "ana", False), ("Steam", "ana", True), ("https://shop.example", "", True)):
            watcher = LoginWatcher()
            watcher.moved(Field(True, False, place, "user", "user"))
            watcher.moved(Field(True, True, place, "pass", "pass"), login)
            watcher.typed("abc")
            self.assertEqual(bool(watcher.finish()), kept, place)

    def test_starting_again(self):
        self.watcher.moved(SECRET)
        self.type("wrong")
        self.watcher.selected()
        self.type("right")
        self.assertEqual(self.watcher.finish().password, "right")
        self.watcher.moved(SECRET)
        self.type("wrong")
        self.watcher.lost()
        self.watcher.counted(0)  # cleared by the page
        self.type("right")
        self.assertEqual(self.watcher.finish().password, "right")


class VerdictTest(unittest.TestCase):
    def decide(self, login, password, *accounts):
        return verdict(Candidate(SHOP, login, "email", password), accounts, lambda account: {"ana": "1", "bia": "2"}[account.login])

    def test_verdicts(self):
        ana, bia = kept("ana"), kept("bia")
        self.assertEqual(self.decide("ana", "1"), ("ask", None))
        self.assertEqual(self.decide("caio", "9", ana, bia), ("ask", None))      # one more in the same site
        self.assertIsNone(self.decide("ana", "1", ana, bia))                       # nothing new
        self.assertEqual(self.decide("ana", "9", ana, bia), ("update", [ana]))
        self.assertEqual(self.decide("", "9", ana, bia), ("update", [ana, bia]))  # changing a password, on a page without the login
        self.assertIsNone(self.decide("", "2", ana, bia))


if __name__ == "__main__":
    unittest.main()
