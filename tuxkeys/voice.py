"""Typing by voice, on this computer alone: what is said is never sent anywhere.

The recognizer is Vosk (https://alphacephei.com/vosk, Apache 2.0). It and each language are downloaded once, when the
user asks for them, and checked against the sums below. The microphone is only open while the key is lit.
"""
import ctypes
import hashlib
import io
import json
import os
import platform
import shutil
import subprocess
import threading
import urllib.request
import zipfile
from array import array

from gi.repository import GLib

from .store import FOLDER

HOME = os.path.join(FOLDER, "voice")
LIBRARY = os.path.join(HOME, "libvosk.so")
RATE, CHUNK = 16000, 3200          # samples in a second, bytes read at once: a tenth of a second
_WHEELS = "https://files.pythonhosted.org/packages/"
ENGINES = {                         # vosk 0.3.45, from PyPI
    "x86_64": (_WHEELS + "fc/ca/83398cfcd557360a3d7b2d732aee1c5f6999f68618d1645f38d53e14c9ff/vosk-0.3.45-py3-none-manylinux_2_12_x86_64.manylinux2010_x86_64.whl",
               7173758, "25e025093c4399d7278f543568ed8cc5460ac3a4bf48c23673ace1e25d26619f"),
    "aarch64": (_WHEELS + "a4/23/3130a69fa0bf4f5566a52e415c18cd854bf561547bb6505666a6eb1bb625/vosk-0.3.45-py3-none-manylinux2014_aarch64.whl",
                2368543, "54efb47dd890e544e9e20f0316413acec7f8680d04ec095c6140ab4e70262704"),
    "armv7l": (_WHEELS + "32/6d/728d89a4fe8d0573193eb84761b6a55e25690bac91e5bbf30308c7f80051/vosk-0.3.45-py3-none-linux_armv7l.whl",
               2388263, "4221f83287eefe5abbe54fc6f1da5774e9e3ffcbbdca1705a466b341093b072e"),
}
_MODELS = "https://alphacephei.com/vosk/models/{}.zip"
LANGUAGES = {                       # name, bytes, MD5 as published
    "ar": ("vosk-model-small-ar-0.3", 104351896, "0eb578c0779f85ef039b7ee5bc1b64ed"),
    "ca": ("vosk-model-small-ca-0.4", 43405881, "5dc7901815fef3dc8b784b31f309385c"),
    "cs": ("vosk-model-small-cs-0.4-rhasspy", 46088666, "df5ddac5ee8632f6b46a6fc751953286"),
    "de": ("vosk-model-small-de-0.15", 46499967, "4f21f92c0897b48287ef8839420608eb"),
    "en": ("vosk-model-small-en-us-0.15", 41205931, "09ab50ccd62b674cbaa231b825f9c1cb"),
    "en_GB": ("vosk-model-small-en-gb-0.15", 42757500, "6afd611b04b2b47c129c3615dc502383"),
    "en_IN": ("vosk-model-small-en-in-0.4", 37573330, "62fd085f33c8c5fc01a235030e2a1fe3"),
    "eo": ("vosk-model-small-eo-0.42", 43839401, "3e9319ca789fa06fd3efa68d51c85d6b"),
    "es": ("vosk-model-small-es-0.42", 39817833, "2d5c94f9859a84881a0ef744738ebd31"),
    "fa": ("vosk-model-small-fa-0.42", 53431220, "cc2b18af256ffab2c44055f6a02ecb3d"),
    "fr": ("vosk-model-small-fr-0.22", 42233323, "8873b1234503f6edd55f54bfff31cf3e"),
    "gu": ("vosk-model-small-gu-0.42", 108054987, "4595a6f0cc0c88fee6eec7d80496fc10"),
    "hi": ("vosk-model-small-hi-0.22", 44458845, "80f1265262c9a8a515f2707498e1b485"),
    "it": ("vosk-model-small-it-0.22", 49665141, "fbd8f9c72cbb8c3dfa3e4581bd3585f4"),
    "ja": ("vosk-model-small-ja-0.22", 49704573, "0e3163dd62dfb0d823353718ac3cbf79"),
    "ka": ("vosk-model-small-ka-0.42", 45682310, "7e95b6a69b60a5f1c45e29d1cd2ac353"),
    "kk": ("vosk-model-small-kz-0.42", 59697294, "1c7dc487ac5e0c24acfa7566c106ba2d"),
    "ko": ("vosk-model-small-ko-0.22", 86914329, "fa8029a173787a159e0e72fe6135f890"),
    "ky": ("vosk-model-small-ky-0.42", 51041096, "541eb45589c2b6f8350905086a76f072"),
    "nl": ("vosk-model-small-nl-0.22", 40441176, "4582e1f20d6849099da08511f9797017"),
    "pl": ("vosk-model-small-pl-0.22", 52979372, "91cbbd6231320467da672be31827b6ac"),
    "pt": ("vosk-model-small-pt-0.3", 32453112, "458c69371c5a0b9ab6ee8fa417bf89da"),
    "ru": ("vosk-model-small-ru-0.22", 46236750, "d1759dc83eb8fd87850129afbd9f4b7b"),
    "sv": ("vosk-model-small-sv-rhasspy-0.15", 303504931, "5ae431c65fe8636692118792daa22ecc"),
    "te": ("vosk-model-small-te-0.42", 60544249, "ae3c093fd7dd883d462983b15900ca61"),
    "tg": ("vosk-model-small-tg-0.22", 51879043, "fca4e40de915a5bd2f30e32d60af45c0"),
    "tr": ("vosk-model-small-tr-0.3", 36855784, "198511631860597639a0ebf779263fcf"),
    "uk": ("vosk-model-small-uk-v3-small", 143914407, "3188e41b4a38369d8b9527d0149616ab"),
    "uz": ("vosk-model-small-uz-0.22", 51061189, "4d75acfef76fe919c8fb68cd1179c182"),
    "vi": ("vosk-model-small-vn-0.4", 33656337, "b31b474a1ef75488c5fa575f8e2a1269"),
    "zh": ("vosk-model-small-cn-0.22", 43898754, "d1a8e82933dcc7632667c036b0bb3dbb"),
}
NAMES = {"zh": "中文", "eo": "Esperanto", "gu": "ગુજરાતી", "hi": "हिन्दी", "ja": "日本語", "ka": "ქართული", "kk": "Қазақша", "ko": "한국어", "ky": "Кыргызча", "te": "తెలుగు", "tg": "Тоҷикӣ", "uz": "Oʻzbekcha",
         "en": "English (US)", "en_GB": "English (UK)", "en_IN": "English (India)"}
RECORDERS = (("parec", f"--rate={RATE}", "--channels=1", "--format=s16le", "--raw", "--latency-msec=60"),
             ("arecord", "-q", "-r", str(RATE), "-c", "1", "-f", "S16_LE", "-t", "raw"),
             ("gst-launch-1.0", "-q", "autoaudiosrc", "!", "audioconvert", "!", "audioresample", "!", f"audio/x-raw,format=S16LE,rate={RATE},channels=1", "!", "fdsink"))
SIGNS = {                           # said out loud, written as a sign; only words nobody says by chance
    "pt": {"vírgula": ",", "ponto final": ".", "ponto de interrogação": "?", "ponto de exclamação": "!", "dois pontos": ":", "ponto e vírgula": ";", "nova linha": "\n", "novo parágrafo": "\n\n"},
    "en": {"comma": ",", "full stop": ".", "question mark": "?", "exclamation mark": "!", "exclamation point": "!", "semicolon": ";", "new line": "\n", "new paragraph": "\n\n"},
    "es": {"coma": ",", "punto final": ".", "punto y seguido": ".", "signo de interrogación": "?", "signo de exclamación": "!", "dos puntos": ":", "punto y coma": ";", "nueva línea": "\n", "punto y aparte": ".\n"},
    "fr": {"virgule": ",", "point final": ".", "point d'interrogation": "?", "point d'exclamation": "!", "deux points": ":", "point virgule": ";", "à la ligne": "\n"},
    "de": {"komma": ",", "punkt": ".", "fragezeichen": "?", "ausrufezeichen": "!", "doppelpunkt": ":", "semikolon": ";", "neue zeile": "\n", "neuer absatz": "\n\n"},
    "it": {"virgola": ",", "punto fermo": ".", "punto interrogativo": "?", "punto esclamativo": "!", "due punti": ":", "punto e virgola": ";", "a capo": "\n"},
}


def recorder():
    return next((command for command in RECORDERS if shutil.which(command[0])), None)


def available():
    return recorder() is not None and platform.machine() in ENGINES


def installed():
    return [code for code in LANGUAGES if os.path.isdir(os.path.join(HOME, code, "am")) or os.path.isfile(os.path.join(HOME, code, "final.mdl"))] if os.path.exists(LIBRARY) else []


def among(wanted, codes):
    """Which of these codes serve the wanted languages, such as ["pt_BR", "en"], in that order."""
    found = [name for code in wanted for name in (code, code.split("_")[0]) if name in codes]
    return list(dict.fromkeys(found))


def choose(wanted):
    """The best installed language; any is better than none."""
    have = installed()
    return (among(wanted, have) + have + [None])[0]


def megabytes(code):
    missing = 0 if os.path.exists(LIBRARY) else ENGINES.get(platform.machine(), ("", 0))[1]
    return round((LANGUAGES[code][1] + missing) / 1e6)


# ---- what was said, as text ----------------------------------------------------

def write_down(said, code, start):
    """Signs instead of their names, capitals where sentences start. Returns (text, does the next one start a sentence)."""
    words, signs, text = said.split(), SIGNS.get(code.split("_")[0], {}), ""
    longest = max((len(name.split()) for name in signs), default=0)
    while words:
        size = next((n for n in range(min(longest, len(words)), 0, -1) if " ".join(words[:n]) in signs), 0)
        if size:
            sign = signs[" ".join(words[:size])]
            text, start = text.rstrip(" ") + sign + ("" if sign.endswith("\n") else " "), start if sign in ",:;" else True
            del words[:size]
            continue
        word = words.pop(0)
        text, start = text + (word[:1].upper() + word[1:] if start else word) + " ", False
    return text.rstrip(" "), start


# ---- downloading ---------------------------------------------------------------

class Damaged(Exception):
    pass


def _fetch(address, size, kind, wanted, tell, cancelled):
    """The whole file in memory, or an error: nothing half done reaches the disk."""
    total, sums, parts = 0, hashlib.new(kind), []
    with urllib.request.urlopen(urllib.request.Request(address, headers={"User-Agent": "TuxKeys"}), timeout=30) as reply:
        while True:
            part = reply.read(1 << 16)
            if not part:
                break
            total += len(part)
            if total > size or cancelled():
                raise Damaged
            sums.update(part)
            parts.append(part)
            tell(len(part))
    if sums.hexdigest() != wanted:
        raise Damaged
    return b"".join(parts)


def unpack_model(content, code):
    """The archive has one folder inside; its files go to ours, and nowhere else."""
    target = os.path.join(HOME, code)
    shutil.rmtree(target + ".new", ignore_errors=True)
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        for info in archive.infolist():
            path = os.path.normpath(info.filename).split(os.sep)[1:]
            if info.is_dir() or not path or ".." in path:
                continue
            place = os.path.join(target + ".new", *path)
            os.makedirs(os.path.dirname(place), exist_ok=True)
            with archive.open(info) as source, open(place, "wb") as file:
                shutil.copyfileobj(source, file)
    shutil.rmtree(target, ignore_errors=True)
    os.replace(target + ".new", target)


def download(code, progress, done):
    """In the background. `progress` gets 0 to 1 and `done` whether it worked, both in the main loop. Returns a way to cancel."""
    stopped = threading.Event()
    name, size, wanted = LANGUAGES[code]
    engine = None if os.path.exists(LIBRARY) else ENGINES[platform.machine()]
    total, had, told = size + (engine[1] if engine else 0), [0], [0]

    def tell(more):
        had[0] += more
        if had[0] - told[0] > total / 100:
            told[0] = had[0]
            GLib.idle_add(lambda share=had[0] / total: progress(share) and False)

    def work():
        try:
            os.makedirs(HOME, mode=0o700, exist_ok=True)
            if engine:
                with zipfile.ZipFile(io.BytesIO(_fetch(engine[0], engine[1], "sha256", engine[2], tell, stopped.is_set))) as wheel:
                    with open(LIBRARY + ".new", "wb") as file:
                        file.write(wheel.read("vosk/libvosk.so"))
                os.replace(LIBRARY + ".new", LIBRARY)
            unpack_model(_fetch(_MODELS.format(name), size, "md5", wanted, tell, stopped.is_set), code)
            worked = True
        except (OSError, Damaged, KeyError, zipfile.BadZipFile):
            worked = False
        if not stopped.is_set():
            GLib.idle_add(lambda: done(worked) and False)
    threading.Thread(target=work, daemon=True).start()
    return stopped.set


def remove(code):
    if code in LANGUAGES:
        shutil.rmtree(os.path.join(HOME, code), ignore_errors=True)


# ---- listening -----------------------------------------------------------------

class _Vosk:
    """The few functions of the library that are needed."""

    def __init__(self):
        library = ctypes.CDLL(LIBRARY)
        pointer, text = ctypes.c_void_p, ctypes.c_char_p
        for name, result, arguments in (("set_log_level", None, (ctypes.c_int,)), ("model_new", pointer, (text,)), ("model_free", None, (pointer,)),
                                        ("recognizer_new", pointer, (pointer, ctypes.c_float)), ("recognizer_free", None, (pointer,)),
                                        ("recognizer_accept_waveform", ctypes.c_int, (pointer, text, ctypes.c_int)),
                                        ("recognizer_result", text, (pointer,)), ("recognizer_partial_result", text, (pointer,)), ("recognizer_final_result", text, (pointer,))):
            function = getattr(library, "vosk_" + name)
            function.restype, function.argtypes = result, arguments
            setattr(self, name, function)
        self.set_log_level(-1)


class Listener:
    """heard(text, final) and ended(worked) are called in the main loop."""
    _engine, _model, _loaded = None, None, None      # a model takes a second to load: it stays

    def __init__(self, heard, ended):
        self._heard, self._ended = heard, ended
        self._recorder, self._on, self.level, self.code = None, False, 0.0, None

    @property
    def active(self):
        return self._on

    def start(self, code):
        command = recorder()
        if self._on or not command or code not in installed():
            return False
        self._on, self.level, self.code = True, 0.0, code
        threading.Thread(target=self._work, args=(command, code), daemon=True).start()
        return True

    def stop(self):
        """What was being said is still written."""
        self._on = False
        if self._recorder:
            self._recorder.terminate()

    def _tell(self, function, *arguments):
        GLib.idle_add(lambda: function(*arguments) and False)

    def _work(self, command, code):
        kind, worked, recognizer = type(self), False, None
        try:
            kind._engine = kind._engine or _Vosk()
            if kind._loaded != code:
                if kind._model:
                    kind._engine.model_free(kind._model)
                kind._model, kind._loaded = kind._engine.model_new(os.path.join(HOME, code).encode()), code
            if not kind._model:
                kind._loaded = None
                raise OSError("model")
            engine, recognizer, last = kind._engine, kind._engine.recognizer_new(kind._model, RATE), ""
            self._recorder = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            if not self._on:  # turned off while loading
                self._recorder.terminate()
            while True:
                sound = self._recorder.stdout.read(CHUNK)
                if not sound:
                    break
                worked = True
                samples = array("h", sound[:len(sound) // 2 * 2])
                loud = sum(abs(s) for s in samples[::8]) / max(1, len(samples[::8])) / 6000
                self.level = max(min(1.0, loud), self.level * .8)
                if engine.recognizer_accept_waveform(recognizer, sound, len(sound)):
                    text, final = json.loads(engine.recognizer_result(recognizer))["text"], True
                else:
                    text, final = json.loads(engine.recognizer_partial_result(recognizer))["partial"], False
                if text != last or final:
                    last = "" if final else text
                    if text or final:
                        self._tell(self._heard, text, final)
            rest = json.loads(engine.recognizer_final_result(recognizer))["text"]
            if rest:
                self._tell(self._heard, rest, True)
            self._recorder.wait(2)
        except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
            worked = False
        finally:
            if recognizer:
                kind._engine.recognizer_free(recognizer)
            asked, self._on, self._recorder = not self._on, False, None
            self._tell(self._ended, worked or asked)
