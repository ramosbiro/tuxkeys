# Contributing to TuxKeys

Thank you for being here. English or Portuguese, both are fine.

## Report that it works, or that it does not

Open an issue with the output of `tuxkeys doctor`. Reports of success matter too: they go into [docs/TESTED.md](docs/TESTED.md).

## Fix a translation

Each language is one file in `tuxkeys/i18n`, with about a hundred short texts. Most were written without a native speaker, so corrections are especially welcome. Layout names come from [xkeyboard-config](https://gitlab.freedesktop.org/xkeyboard-config/xkeyboard-config), and so do the layouts themselves: if a key is wrong there, it is wrong in every application.

## Change the code

    sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-gtklayershell-0.1   # or your distribution's names
    python3 -m tuxkeys          # run it
    make check                  # test it

| File | Job |
|---|---|
| `board.py` | what a touch does: latching modifiers, key down and up |
| `geometry.py` | which keys exist and how wide they are |
| `xkb.py` | labels of any layout, through libxkbcommon |
| `layouts.py` | asks each desktop which layout is in use, and switches it |
| `uinput.py` | the virtual keyboard |
| `window.py`, `settings.py` | drawing, touch, panels |
| `focus.py` | notices text fields, through AT-SPI |
| `clipboard.py`, `emoji.py`, `words/` | copies and pasting, emoji, word suggestions |
| `store.py`, `config.py`, `theme.py` | what is saved, backup, colors |
| `rival.py` | pauses Plasma's own keyboard |

To support another desktop, add a class to `layouts.py` with `read()` and, if possible, `switch()`.

Keep it small: only the Python standard library, PyGObject and what desktops already ship. Add a test when you change `board.py` or `geometry.py`. One subject per pull request.
