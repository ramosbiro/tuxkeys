#!/usr/bin/env python3
"""Rebuilds tuxkeys/words/*.gz: update-words.py <folder with FrequencyWords lists> [folder with words to leave out]

Source: https://github.com/hermitdave/FrequencyWords (CC BY-SA 4.0), counted in OpenSubtitles 2018.
With hunspell dictionaries installed, words the spelling checker refuses are dropped, and words it
only accepts with a capital letter (German nouns, names) get one.
"""
import gzip
import os
import subprocess
import sys

MOST = 30000
HUNSPELL = {"ar": "ar", "bg": "bg_BG", "bs": "bs_BA", "ca": "ca", "cs": "cs_CZ", "da": "da_DK", "de": "de_DE", "el": "el_GR", "en": "en_US", "es": "es_ES", "et": "et_EE", "eu": "eu",
            "fr": "fr_FR", "gl": "gl_ES", "he": "he_IL", "hr": "hr_HR", "hu": "hu_HU", "id": "id_ID", "is": "is_IS", "it": "it_IT", "kk": "kk_KZ", "lt": "lt_LT", "lv": "lv_LV", "nl": "nl_NL",
            "no": "nb_NO", "pl": "pl_PL", "pt": "pt_PT", "pt_br": "pt_BR", "ro": "ro_RO", "ru": "ru_RU", "sk": "sk_SK", "sl": "sl_SI", "sq": "sq_AL", "sr": "sr_RS", "sv": "sv_SE", "tr": "tr_TR",
            "uk": "uk_UA", "vi": "vi_VN"}
RENAME = {"no": "nb", "pt_br": "pt_BR", "sr": "sr_Latn"}
LEAVE_OUT = ("ka", "ml")   # broken encoding and too small at the source
CYRILLIC = str.maketrans("abvgdđežzijklmnoprstćufhcčš", "абвгдђежзијклмнопрстћуфхцчш")


def accepted(words, dictionary):
    found = subprocess.run(["hunspell", "-i", "utf-8", "-d", dictionary, "-G"], input="\n".join(words), capture_output=True, text=True)
    return set(found.stdout.split("\n")) if found.returncode == 0 and found.stdout.strip() else None


source, refused = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None
os.makedirs("tuxkeys/words", exist_ok=True)
for name in sorted(os.listdir(source)):
    if not name.endswith(".txt") or name[:-4] in LEAVE_OUT:
        continue
    language = name[:-4]
    with open(os.path.join(source, name), encoding="utf-8") as file:
        words = [line.split(" ")[0] for line in file]
    words = [w for w in words if 1 < len(w) < 25 and w.replace("'", "").replace("-", "").replace("’", "").isalpha() and w[0].isalpha() and w[-1].isalpha()]
    bad = set()
    if refused:
        path = os.path.join(refused, language.split("_")[0])
        if os.path.exists(path):
            with open(path, encoding="utf-8") as file:
                bad = {line.strip().lower() for line in file}
    words = [w for w in words if w not in bad]
    total, checked = len(words), "no speller"
    if language in HUNSPELL:
        small, large = accepted(words, HUNSPELL[language]), accepted([w.capitalize() for w in words], HUNSPELL[language])
        if small and large and len(small) > 4000:
            words, checked = [w if w in small else w.capitalize() for w in words if w in small or w.capitalize() in large], "checked"
    words = list(dict.fromkeys(words))[:MOST]
    with open(f"tuxkeys/words/{RENAME.get(language, language)}.gz", "wb") as file:
        file.write(gzip.compress("\n".join(words).encode(), 9, mtime=0))
    print(f"{language:6} {total:6} -> {len(words):6} {checked:10} {os.path.getsize(f'tuxkeys/words/{RENAME.get(language, language)}.gz') // 1024:4} KB  {' '.join(words[200:206])}")
    if language == "sr":  # one language, two alphabets
        for latin, cyrillic in (("lj", "љ"), ("nj", "њ"), ("dž", "џ")):
            words = [w.replace(latin, cyrillic) for w in words]
        with open("tuxkeys/words/sr.gz", "wb") as file:
            file.write(gzip.compress("\n".join(w.translate(CYRILLIC) for w in words).encode(), 9, mtime=0))
