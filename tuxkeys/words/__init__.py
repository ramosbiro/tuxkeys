"""Suggests words while typing, offline, from the languages the user chose."""
import bisect
import functools
import gzip
import os
import unicodedata

from ..i18n import language as interface_language

_FOLDER = os.path.dirname(__file__)
_JOINERS = "'’-"
# layouts named after a country or anything else that is not its language
_LAYOUTS = {"br": "pt_BR", "us": "en", "gb": "en", "au": "en", "ca": "fr", "ie": "en", "za": "en", "nz": "en", "latam": "es", "at": "de", "ch": "de", "be": "nl", "se": "sv", "dk": "da", "no": "nb",
            "cz": "cs", "gr": "el", "ua": "uk", "rs": "sr", "si": "sl", "ba": "bs", "ee": "et", "il": "he", "ir": "fa", "ara": "ar", "eg": "ar", "ma": "ar", "dz": "ar", "sy": "ar", "iq": "ar",
            "vn": "vi", "my": "ms", "al": "sq", "hr": "hr", "me": "sr_Latn", "mt": "en", "in": "en"}

NAMES = {"ar": "العربية", "bg": "Български", "bs": "Bosanski", "ca": "Català", "cs": "Čeština", "da": "Dansk", "de": "Deutsch", "el": "Ελληνικά", "en": "English", "es": "Español", "et": "Eesti",
         "eu": "Euskara", "fa": "فارسی", "fi": "Suomi", "fr": "Français", "gl": "Galego", "he": "עברית", "hr": "Hrvatski", "hu": "Magyar", "id": "Indonesia", "is": "Íslenska", "it": "Italiano",
         "lt": "Lietuvių", "lv": "Latviešu", "mk": "Македонски", "ms": "Melayu", "nb": "Norsk", "nl": "Nederlands", "pl": "Polski", "pt": "Português", "pt_BR": "Português (BR)", "ro": "Română",
         "ru": "Русский", "sk": "Slovenčina", "sl": "Slovenščina", "sq": "Shqip", "sr": "Српски", "sr_Latn": "Srpski", "sv": "Svenska", "tr": "Türkçe", "uk": "Українська", "vi": "Tiếng Việt"}


def available():
    return sorted(name[:-3] for name in os.listdir(_FOLDER) if name.endswith(".gz"))


def fold(text):
    """Without accents and case: people type "voce" and mean "você"."""
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c)).replace("đ", "d").replace("ł", "l").replace("ø", "o").replace("ı", "i")


def for_layout(layout, variant=""):
    if layout == "rs" and "latin" in variant:
        return "sr_Latn"
    found = _LAYOUTS.get(layout, layout)
    return found if found in available() else None


def belongs(character):
    return character.isalpha() or unicodedata.combining(character) != 0 or character in _JOINERS


@functools.lru_cache(maxsize=4)
def _load(language):
    """Sorted (folded, rank, word), and the best word of each folded form."""
    with gzip.open(os.path.join(_FOLDER, language + ".gz"), "rt", encoding="utf-8") as file:
        words = file.read().split("\n")
    entries = sorted((fold(word), rank, word) for rank, word in enumerate(words))
    best = {}
    for folded, _rank, word in entries:
        best.setdefault(folded, word)
    return entries, best, set(words)


class Suggester:
    def __init__(self, config):
        self._config = config

    def languages(self, layout):
        """The chosen ones; by default those of the layout in use and of the interface."""
        chosen = self._config["dictionaries"]
        if chosen is None:
            mine = interface_language()
            chosen = [for_layout(*layout), {"pt": "pt_BR"}.get(mine, mine)]
        return [name for name in dict.fromkeys(chosen) if name in available()]

    def warm(self, layout):
        for language in self.languages(layout):
            _load(language)

    def knows(self, word, layout):
        return word.lower() in self._mine() or any(word in _load(name)[2] or word.lower() in _load(name)[2] for name in self.languages(layout))

    def _mine(self):
        return self._config["my_words"]

    def suggest(self, typed, layout, count=4):
        if not typed or not typed[0].isalpha():
            return []
        folded, scores = fold(typed), {}

        def offer(word, score):
            if word not in scores or score < scores[word]:
                scores[word] = score
        for word in self._mine():
            if fold(word).startswith(folded):
                offer(word, -1)
        for order, name in enumerate(self.languages(layout)):
            entries, best, _all = _load(name)
            start = bisect.bisect_left(entries, (folded,))
            end = bisect.bisect_left(entries, (folded + "\U0010ffff",))
            for key, rank, word in entries[start:end]:
                # the whole word beats its continuations, and what was typed with accents keeps them
                offer(word, rank * (.15 if key == folded else 1) * (1 if word.lower().startswith(typed.lower()) else 1.6) + order * 400)
            if len(folded) > 2 and end - start < 3:
                for guess in self._slips(folded):
                    if guess in best:
                        offer(best[guess], 40000)
        words = sorted(scores, key=scores.get)
        shaped = [self._shape(typed, word) for word in words[:count + 2]]
        return [word for word in dict.fromkeys(shaped) if word != typed][:count]

    @staticmethod
    def _slips(word):
        """One slip away: a letter missing, doubled, swapped or wrong."""
        if len(word) == 3:  # too short for guesses beyond swapped letters
            yield from (word[1] + word[0] + word[2], word[0] + word[2] + word[1])
            return
        letters = sorted(set("abcdefghijklmnopqrstuvwxyz") if word.isascii() else {chr(c) for c in range(min(map(ord, word)) - 20, max(map(ord, word)) + 20) if chr(c).isalpha()})
        for i in range(len(word) + 1):
            head, tail = word[:i], word[i:]
            if tail:
                yield head + tail[1:]
                yield from (head + c + tail[1:] for c in letters)
            if len(tail) > 1:
                yield head + tail[1] + tail[0] + tail[2:]
            yield from (head + c + tail for c in letters)

    @staticmethod
    def _shape(typed, word):
        if len(typed) > 1 and typed.isupper():
            return word.upper()
        return word[0].upper() + word[1:] if typed[0].isupper() else word

    def add(self, word):
        self._config.change(my_words=([word] + [other for other in self._mine() if other != word])[:2000])
