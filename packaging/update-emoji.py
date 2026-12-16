#!/usr/bin/env python3
"""Rebuilds tuxkeys/emoji.json from Unicode's emoji-test.txt: update-emoji.py emoji-test.txt"""
import json
import re
import sys

# pairs whose toned forms are spelled out person by person, and the emoji that stands for them
PAIRS = {"🫱‍🫲": "🤝", "🧑‍🐰‍🧑": "👯", "👨‍🐰‍👨": "👯‍♂️", "👩‍🐰‍👩": "👯‍♀️", "🧑‍🫯‍🧑": "🤼", "👨‍🫯‍👨": "🤼‍♂️", "👩‍🫯‍👩": "🤼‍♀️",
         "👩‍🤝‍👩": "👭", "👩‍🤝‍👨": "👫", "👨‍🤝‍👨": "👬", "🧑‍❤‍💋‍🧑": "💏", "🧑‍❤‍🧑": "💑"}
TONE = re.compile("[\U0001F3FB-\U0001F3FF]")
groups, tones, plain, version = [], {}, {}, ""
for line in open(sys.argv[1], encoding="utf-8"):
    if line.startswith("# Version:"):
        version = line.split()[-1]
    elif line.startswith("# group:"):
        groups.append([])
    elif "; fully-qualified" in line:
        text = "".join(chr(int(code, 16)) for code in line.split(";")[0].split())
        key = TONE.sub("", text).replace("️", "")
        if TONE.search(text):
            tones.setdefault(plain.get(key, key), []).append(text)
        else:
            plain[key] = text
            groups[-1].append(text)
for pair, emoji in PAIRS.items():
    tones.setdefault(emoji, []).extend(tones.pop(pair, []))
groups = [group for group in groups if group]  # "Component" holds no complete emoji
assert len(groups) == 9, len(groups)
with open("tuxkeys/emoji.json", "w", encoding="utf-8") as file:
    json.dump({"unicode": version, "groups": groups, "tones": tones}, file, ensure_ascii=False, separators=(",", ":"))
print(version, [len(g) for g in groups], sum(map(len, groups)) + sum(map(len, tones.values())), "emoji")
assert all(emoji in plain.values() for emoji in tones)
