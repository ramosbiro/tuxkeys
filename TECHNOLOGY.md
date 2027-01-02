# TuxKeys: how it is made

[Português](TECNOLOGIA.md) · [Back to the README](README.md)

TuxKeys is a complete on-screen keyboard for Linux, which is also a touchpad and a gamepad. The hard part is Wayland: by design, an ordinary program cannot send keys to another one, stay above everything or know which field has the focus. TuxKeys types through a virtual device of the kernel and uses the interface that each desktop offers for the rest.

This document describes version 0.7.0.

## Stack

| Layer | Technology | Why |
|---|---|---|
| Program | Python 3.10 or later and PyGObject | No build step; the dependencies come from the distribution |
| Window and drawing | GTK 3, Cairo and Pango | Precise drawing of keys, and text in many scripts |
| Position on the screen | Wayland layer-shell, or an X11 dock | Stays on top without taking the focus from the program in use |
| Keys, mouse, touchpad and gamepad | uinput, through ioctl | The system sees ordinary devices, in Wayland, in X11 and in games |
| Layouts | libxkbcommon (through ctypes) and the XKB database | The same source that the desktop uses to interpret the keys |
| Focused field | AT-SPI, the accessibility bus | Tells the type and the address of the field that was touched |
| Touch on a field | KWin, over D-Bus | Tells when a text field is in use and if the last thing used was a touch screen. The touches themselves are never read |
| Logins | Secret Service over D-Bus | Passwords stay in the keyring of the system |
| Voice typing | Vosk, loaded through ctypes | Recognition on the computer itself |
| Word suggestions | Frequency lists compressed with gzip | Works offline, with a binary search in memory |
| Game mode of Steam | gamescope, InputPlumber and the debugging port of Steam | Lets the keyboard button of Steam open TuxKeys above the game |
| Packages | deb, rpm and PKGBUILD | The main families of distributions |

## Architecture

```mermaid
flowchart LR
  TOUCH["Touch or gamepad"] --> WINDOW["Window: GTK 3 and Cairo"]
  XKB["libxkbcommon and XKB database"] -->|"labels"| WINDOW
  DESKTOP["Desktop: layout in use"] --> WINDOW
  WINDOW --> BOARD["Key and gesture logic"]
  BOARD --> UINPUT["Virtual devices (uinput)"]
  UINPUT --> SYSTEM["Kernel, desktop and programs"]
  FOCUS["AT-SPI: focused field"] --> LOGINS["Login rules"]
  KEYRING["Secret Service"] <--> LOGINS
  LOGINS --> WINDOW
  VOICE["Voice typing (Vosk)"] --> BOARD
  WORDS["Word lists"] --> WINDOW
```

The rules are apart from the window. [`board.py`](tuxkeys/board.py) decides what happens when a key is touched, [`pad.py`](tuxkeys/pad.py) interprets the fingers on the touchpad and [`logins.py`](tuxkeys/logins.py) decides when to offer or save a login. None of them depends on GTK, so they are tested alone.

[`uinput.py`](tuxkeys/uinput.py) creates four devices: keyboard, mouse, touchpad and gamepad. From the kernel on, the path is the same as that of physical hardware. [`layouts.py`](tuxkeys/layouts.py) has one class for each environment (Plasma, GNOME, Sway, Hyprland and X11), with the same interface to read and switch layouts.

[`tray.py`](tuxkeys/tray.py) is the icon in the notification area. It speaks StatusNotifierItem and its menu protocol directly over D-Bus, with no extra library, on a connection of its own: closing it is what makes the panel take the icon away.

## Engineering decisions

**1. What the key shows is what it types.**
Problem: uinput sends key codes, not characters, and the result depends on the layout of the desktop. Drawings made by hand would be wrong in part of the layouts. Solution: [`xkb.py`](tuxkeys/xkb.py) asks libxkbcommon for the symbols of each key, with the database installed in the system. Consequence: new layouts arrive with the system, and dead keys and AltGr levels are shown without tables for each country.

**2. Gestures delivered as a real touchpad.**
Problem: imitating a pinch with shortcuts does not work in every program. Solution: the program creates a virtual touchpad with up to five contacts and declared dimensions, and forwards the fingers as they are. libinput and the desktop recognize the gesture. Consequence: zoom, rotation and workspace gestures follow the settings of the person. In GNOME, which interrupts a pinch at each touch on the screen, Ctrl and the wheel are used.

**3. A gamepad that games already know.**
Problem: many games identify buttons by their position in the list of the device. Solution: the virtual gamepad has the same declaration as the kernel driver for the Xbox 360 controller, and answers vibration requests. The transparent window only receives touches over the controls: its input region is cut in the shape of each one ([`joystick.py`](tuxkeys/joystick.py)). Consequence: the other touches reach the game.

**4. Suggestions that restore accents, without a server.**
Problem: people type "voce" and want "você". Solution: [`words/`](tuxkeys/words/__init__.py) keeps each word also without accents and case, in sorted order. A binary search finds the prefix, and the frequency orders the results. With few results, words at one typing error of distance are also tried. Consequence: 42 word lists work offline, from what is typed on the keyboard itself.

**5. A login only at the exact address, checked twice.**
Problem: filling in a password at the wrong place is worse than not filling it in. Solution: the login is tied to scheme, host and port. Right before typing, the program asks again about the field, its address and its focus. To save, it compares only the length of the password field with what was typed; if they differ, it does not ask. Consequence: in doubt, nothing is filled in or saved. The rules are in [`logins.py`](tuxkeys/logins.py) and have tests.

**6. Voice typing as an optional part.**
Problem: speech recognition is large, and many people will not use it. Solution: [`voice.py`](tuxkeys/voice.py) downloads the library and the model of one language only when asked, with a fixed size and checksum for each file. The microphone is recorded by a program of the system and stays open only while the key is lit. Consequence: the package stays small and the audio does not leave the computer.

**7. In the game mode, always a way back.**
Problem: above a game, a failure could leave the person without a keyboard or without the gamepad. Solution: [`gamemode.py`](tuxkeys/gamemode.py) runs as a user service. Steam uses its own keyboard again after 6 seconds without a sign from TuxKeys. The previous mode of the gamepad is written to disk and restored even after a failure. Consequence: when TuxKeys stops, the original behavior returns. The debugging port of Steam is never turned on by the program.

## Numbers

Measured in the repository at version 0.5.4, except where noted.

| What was counted | Value |
|---|---|
| Python modules in `tuxkeys/` | 37 |
| Lines of Python in `tuxkeys/` | 9,587 |
| Automated tests executed by `make check` | 101 |
| Interface languages | 81 |
| Word lists | 42, with 1,223,184 entries |
| Voice typing options | 31 |
| Emoji (Unicode 18) | 1,923, plus 2,040 skin tone variants |
| Touch to button in the gamepad, median, recorded in [TESTED.md](docs/TESTED.md) for version 0.3.0 | 0.24 ms, in 300 simulated touches on Sway |

## Quality and releases

- The tests cover keys, layouts, gestures, gamepad, words, logins, themes, backup, voice text, game mode navigation and updates.
- The CI runs them in containers of Debian 12 and 13, Ubuntu 22.04 and 24.04 and the current Fedora.
- A version tag builds the deb and rpm packages and publishes them with `SHA256SUMS`. There is also a PKGBUILD.
- Test builds are published as pre-releases and reach only who asked for them.
- The updater compares the SHA-256 of each file before installing. A copy in the home folder is replaced only when the keyboard and the gamepad are closed. A package needs the administrator password.
- `tuxkeys doctor` prints the state of the system for a report.

## Privacy and security

- There is no telemetry and no account. The network is used to look for new versions on GitHub, which can be turned off, and to download a voice when the person asks.
- What is typed is followed only on the keys of TuxKeys, in memory, to suggest words and to offer to save a login.
- Passwords are stored in the keyring of the system. They do not go to the clipboard, to files, to logs or to the backup. The text of a password field is never read. As in any keyring, programs of the same user can consult it while it is unlocked.
- The clipboard history is kept in a folder readable only by its owner. Copies marked as secret by password managers are left out.
- The [udev rule](data/60-tuxkeys.rules) gives access to `/dev/uinput` only to the user of the active local session. The program does not run as root.
- The only operation with administrator privilege is installing an updated package, through polkit.
- In Chrome and similar browsers, filling in logins needs an accessibility option, turned off until the person turns it on.

[SECURITY.md](SECURITY.md) explains the protection of logins and how to report a problem.

## Known limits

- The login and lock screens belong to the desktop and do not accept external keyboards.
- GNOME has no layer-shell, so the window uses XWayland there.
- In environments without a specific class, the layout is the one of the system and is not followed.
- In the game mode of Steam, the keyboard needs remote debugging already on and InputPlumber. It depends on internal parts of Steam, which may change. Tests of this function on real devices are not recorded in [TESTED.md](docs/TESTED.md).
- Up to gamescope 3.17.1, touches do not reach the on-screen gamepad in that mode.
- Most of the tests recorded used virtual machines and simulated touch. Hyprland, COSMIC, SteamOS and Cinnamon are listed as not tried.
- Most translations were made without a native speaker, and corrections are welcome.
- The packages carry no signature of their own; integrity is checked by SHA-256.

## License and credits

- TuxKeys: [GPL-3.0-or-later](LICENSE).
- Word lists: derived from FrequencyWords, by Hermit Dave, counted in OpenSubtitles 2018, under [CC BY-SA 4.0](tuxkeys/words/README.md). The changes made are described in the same file.
- [Vosk](https://alphacephei.com/vosk/): Apache 2.0, as noted in the source. The library and the models are downloaded on request and are not in the package.
- Emoji list: generated from the `emoji-test.txt` file of Unicode.
- libxkbcommon, xkeyboard-config, GTK, Cairo, Pango and AT-SPI are used from the system and are not distributed with the project.
- The website uses the Atkinson and Routed Gothic fonts, [SIL Open Font License 1.1](docs/fontes), which are not part of the program.

Independent project, not affiliated with any desktop, distribution or manufacturer.
