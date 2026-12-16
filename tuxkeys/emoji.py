"""Every Unicode emoji, in the order of the Unicode charts."""
import functools
import json
import os

RECENT = 24
TABS = ("🕘", *"😀👋🐻🍔🚗⚽💡🔣🏁", "🖼️")  # recent, Unicode's nine groups, stickers
MINE = len(TABS) - 1


@functools.lru_cache(maxsize=1)
def data():
    with open(os.path.join(os.path.dirname(__file__), "emoji.json"), encoding="utf-8") as file:
        return json.load(file)


def count():
    return sum(map(len, data()["groups"])) + sum(map(len, data()["tones"].values()))


def tones(emoji):
    return data()["tones"].get(emoji, [])


def remember(config, emoji):
    config.change(recent_emoji=([emoji] + [e for e in config["recent_emoji"] if e != emoji])[:RECENT])


def first(config):
    """Favorites, then the latest ones."""
    return config["favorite_emoji"] + [e for e in config["recent_emoji"] if e not in config["favorite_emoji"]]


def toggle_favorite(config, emoji):
    others = [e for e in config["favorite_emoji"] if e != emoji]
    config.change(favorite_emoji=others if emoji in config["favorite_emoji"] else others + [emoji])
