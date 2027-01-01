<p align="center"><img src="data/io.github.ramosbiro.TuxKeys.svg" width="96" alt=""></p>
<h1 align="center">TuxKeys</h1>
<p align="center">A full on-screen keyboard for Linux, with every key and every layout.<br>
<a href="https://ramosbiro.github.io/tuxkeys/">Website</a> · <a href="https://github.com/ramosbiro/tuxkeys/releases/latest">Download</a> · <a href="README.pt-BR.md">Português</a></p>

![TuxKeys on KDE Plasma](docs/shots/plasma.png)

Most on-screen keyboards copy a phone: letters, and little else. TuxKeys is a PC keyboard. F1 to F12, arrows, Ctrl, Super, Alt, AltGr and Del are all there, so shortcuts, terminals and desktop applications work on a touch monitor, a tablet or a handheld.

- **Every layout.** Key labels come from the XKB database of your system (about 600 layouts and variants), not from drawings. What the key shows is what it types. Any of them can be added from TuxKeys itself.
- **Words as you type**, in more than 40 languages, all offline: it completes, brings the accents back and mends a swapped letter.
- **It fits your hands.** Full width, floating, one-handed, or split for two thumbs. Drag it against an edge of the screen and it docks; pull a corner and it resizes. When it gets small it puts keys away instead of making them tiny.
- **Emoji, stickers and clipboard.** All of Unicode 18, your own pictures and GIFs, and everything you copied, ready to paste again.
- **Shortcuts with one finger.** Touch Ctrl, then Shift, then T. Or hold them, as on a real keyboard: it is multitouch.
- **Phone gestures.** Hold a letter for its accents, swipe the space bar to move the cursor.
- **Game mode.** W A S D lit up, keys that stay down while you touch them, sliding between directions, and the game visible behind the split keyboard. From touch to key in 0.27 ms (median of 800 simulated touches on our test machine).
- **A gamepad on the screen.** Sticks, directional pad, A B X Y, shoulders and triggers over the game, at its sides or below it. Games see an Xbox 360 controller. See [below](#the-gamepad).
- **A touchpad beside the keys**, on either side: click by halves, drag, scroll, pinch, gestures of three and four fingers, a wheel between the two clicks, and eight buttons that can hold a key or play a macro.
- **Games in full screen.** The keyboard stays above them, as transparent as you like, or the game moves up and the keyboard takes the room below.
- **Voice typing, offline**, in 31 languages. Download a voice once; from then on, what you say never leaves the computer.
- **Logins filled in**, like on a phone. Sign in once and it asks whether to save the login; next time, touch the field and it waits in the bar. See [below](#logins).
- **Yours.** Twelve themes, and as many of your own as you want, with every color, gradients or a photo, shapes and fonts. Letters and numbers, symbols and special keys have each their colors, for the key, the letter and the border. One backup file brings everything back.
- **The right shape.** ANSI, ISO, Brazilian ABNT2, Japanese JIS and Korean KS, with an interface in 81 languages.

## Install

Download the package from the [latest release](https://github.com/ramosbiro/tuxkeys/releases/latest).

| System | Command |
|---|---|
| Debian, Ubuntu, Mint, Pop!_OS | `sudo apt install ./tuxkeys_*_all.deb` |
| Fedora, Nobara | `sudo dnf install ./tuxkeys-*.noarch.rpm` |
| openSUSE | `sudo zypper install --allow-unsigned-rpm ./tuxkeys-*.noarch.rpm` |
| Bazzite, Silverblue, Kinoite | `sudo rpm-ostree install ./tuxkeys-*.noarch.rpm`, then restart |
| Arch, CachyOS | `makepkg -si` with [this PKGBUILD](packaging/PKGBUILD) |
| Without touching the system | `make install-user` in the source folder |

Open **TuxKeys** from the menu. The same icon hides it. It is one program with two icons: **TuxKeys Gamepad** is a shortcut that goes straight to the [gamepad](#the-gamepad). For a shortcut or a hardware button, use `tuxkeys toggle`.

To have it always at hand, turn on **Settings → Keys → Icon in the notification area**: a touch on the icon beside the clock shows or hides the keyboard, and the right button opens a short menu. GNOME shows these icons with the [AppIndicator extension](https://extensions.gnome.org/extension/615/appindicator-support/).

## Gestures worth knowing

| To | Do |
|---|---|
| Show or hide the emoji in the bar | Touch the smile. Hold it for all the emoji |
| Switch the layout, or add one | Touch the globe. Hold it for the list |
| Float, split, resize, game mode | Open the tools, the four squares |
| Change the opacity | Open the tools and touch Opacity: the whole keyboard, the keys or the background, each down to zero. In game mode, slide along the percentage in the bar |
| Show or hide the touchpad | Touch its button in the bar |
| Dock a floating keyboard | Drag it against the bottom, the top, a side (split) or a low corner (one hand) |
| Pin or remove a copy, pick a skin tone, save a favorite | Hold it |

## Logins

![Two accounts of a shop in the bar, one touch away](docs/shots/logins.webp)

Type a login and a password, e-mail, number or whatever the site wants, and TuxKeys asks whether to save them. The next time you touch that field, the accounts of the site are in the bar: one touch fills in the login and the password. There can be several for the same site. When the password you type is not the one it knows, it asks whether to update it.

- **Settings, Accounts** lists everything by site: search, see, change, remove or add by hand. "Never here" can be undone there too.
- Everything stays in the keyring of your system (KWallet, GNOME Keyring, KeePassXC), never in files of ours, in the clipboard or in the backup.
- A login is offered only at the exact address where it was saved, and the field is checked again right before typing. A page with a similar name gets nothing.
- **Firefox** works as it is. **Chrome, Edge, Brave** and the like only tell which field was touched when opened with an accessibility option: one switch in the same page adds it for you, and takes it away.

## The gamepad

![The gamepad over a game](docs/shots/gamepad.webp)

Open **TuxKeys Gamepad** from the menu, or the tools of the keyboard, before the game. It is the same program: settings, themes, backup and updates are shared, and its buttons can press keys, move the mouse or play your macros. The small button with two sliders, at the bottom, opens its menu: opacity, size of all the buttons, layouts.

- **Edit controls** turns every control yellow. Touch one and it turns green: drag it anywhere, pull its corner or use two fingers to resize it. Duplicate, remove, or add buttons, sticks and directional pads.
- **Change function** gives a button any command of the gamepad, the mouse or the keyboard, several pressed together, or one after the other as a macro. It can stay pressed while you hold it, switch on and off, or repeat.
- A stick can also move the mouse, or press W A S D or the arrows, for games without support for controllers.
- The touch that does not land on a control goes to the game.
- **Layouts** with a name, for each game or each person: a touch changes from one to another. Everything goes in the backup.

Good to know: on a handheld with its own controls, games may take this one as player 2. Steam's game mode (gamescope) shows other programs over the game but, up to version 3.17.1, does not pass them the touches, so there the gamepad needs a newer one; desktop mode has no such limit. The PlayStation and Nintendo letters are only drawings: the game still sees an Xbox controller.

## In the game mode of Steam

On Bazzite, SteamOS and the like, the keyboard button of Steam can open TuxKeys above the game. Choose it in **Settings → Keys → Keyboard in game mode**. It is moved with the gamepad like the keyboard of Steam:

- the directional pad or the stick moves the mark;
- **A** types (hold it for accents) and **B** closes;
- **X** erases, **Y** is space and **L2** is shift;
- **R2** is enter and **L1**/**R1** move the cursor.

It needs Steam with remote debugging on, as Decky Loader leaves it, and InputPlumber. TuxKeys turns neither of them on. Without them, Steam keeps its own keyboard.

## Is my system supported?

| Desktop | Window | Layout |
|---|---|---|
| KDE Plasma (Wayland) | panel | followed and switched |
| GNOME (Wayland) | dock, through XWayland | followed and switched |
| Sway, Hyprland | panel | followed and switched |
| X11 (Xfce, Cinnamon, MATE…) | dock | followed and switched |
| Others with layer-shell (COSMIC, labwc, niri…) | panel | system-wide layout |

To see the keyboard over a full-screen window, touch the pin, in the tools or in the bar of the game mode. GNOME cuts a pinch short at each touch on the screen, so there the programs get Ctrl and the wheel instead.

[TESTED.md](docs/TESTED.md) lists what has actually been tried. The login and lock screens belong to the desktop and no external keyboard can appear there.

## Nothing happens when I touch a key

Run `tuxkeys doctor`. If it says *no access to /dev/uinput*, log out and back in after installing. TuxKeys types by creating a virtual input device, and the package lets only the person logged in at that computer do so. To suggest words it follows what you type on its own keys, in memory only.

It uses the internet for two things: a few times a day it asks GitHub whether there is a new version (Settings, About turns that off), and it downloads a voice when you ask for one. Nothing about you is sent.

## Contributing

Translations, test reports and code are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). It is plain Python, with no build step: `python3 -m tuxkeys`.

## Made with

- **Window and keys:** Python 3, GTK 3, Cairo and Pango; Wayland layer-shell or X11 to stay on top without taking the focus.
- **Input:** the kernel's uinput to type and to be a controller; libinput, through a virtual touchpad, for the gestures.
- **Layouts:** libxkbcommon and the XKB database.
- **Services:** [Vosk](https://alphacephei.com/vosk/) to understand speech; the Secret Service for the accounts; D-Bus and AT-SPI to talk to the desktop.
- **Central idea:** the system sees ordinary devices, and the labels come from the same database the desktop uses, so what the key shows is what it types. Except for the optional voice typing, no dependency outside what distributions already ship.

Architecture, decisions, numbers and limits: **[TECHNOLOGY.md](TECHNOLOGY.md)**.

See the [roadmap](docs/ROADMAP.md) for what comes next.

TuxKeys is one of three siblings: [TuxVolt](https://github.com/ramosbiro/tuxvolt) controls the hardware, and [TuxJoy](https://github.com/ramosbiro/tuxjoy) sets up the built-in controllers of handhelds.

## Support
This project is made by one person, in free time, and it is free, with no ads and no accounts. If it was useful to you, your support, of any amount, helps the work to go on. **[Support](https://ramosbiro.github.io/apoio/?lang=en)** (Pix, for Brazilian banks). A star or a report also helps.

## License

[GPL-3.0-or-later](LICENSE). The word lists in `tuxkeys/words` are [CC BY-SA 4.0](tuxkeys/words/README.md). Not affiliated with any desktop, distribution or manufacturer.
