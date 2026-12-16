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
- **Yours.** Twelve themes, every color, gradients or a picture, shapes, fonts. One backup file brings everything back.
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

Open **TuxKeys** from the menu. The same icon hides it. For a shortcut or a hardware button, use `tuxkeys toggle`.

## Gestures worth knowing

| To | Do |
|---|---|
| Show or hide the emoji in the bar | Touch the smile. Hold it for all the emoji |
| Switch the layout, or add one | Touch the globe. Hold it for the list |
| Float, split, resize, game mode | Open the tools, the four squares |
| Dock a floating keyboard | Drag it against the bottom, the top, a side (split) or a low corner (one hand) |
| Pin or remove a copy, pick a skin tone, save a favorite | Hold it |

## Is my system supported?

| Desktop | Window | Layout |
|---|---|---|
| KDE Plasma (Wayland) | panel | followed and switched |
| GNOME (Wayland) | dock, through XWayland | followed and switched |
| Sway, Hyprland | panel | followed and switched |
| X11 (Xfce, Cinnamon, MATE…) | dock | followed and switched |
| Others with layer-shell (COSMIC, labwc, niri…) | panel | system-wide layout |

Over full-screen windows on Wayland, use the floating keyboard or the game mode.

[TESTED.md](docs/TESTED.md) lists what has actually been tried. The login and lock screens belong to the desktop and no external keyboard can appear there.

## Nothing happens when I touch a key

Run `tuxkeys doctor`. If it says *no access to /dev/uinput*, log out and back in after installing. TuxKeys types by creating a virtual input device, and the package lets only the person logged in at that computer do so. It never uses the network. To suggest words it follows what you type on its own keys, in memory only.

## Contributing

Translations, test reports and code are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). It is plain Python, with no build step: `python3 -m tuxkeys`.

## Made with

Python 3, GTK 3, Cairo and Pango for the window and the keys; Wayland layer-shell or X11 to stay on top without taking the focus; libxkbcommon and the XKB database for the layouts; the kernel's uinput to type; D-Bus and AT-SPI to talk to the desktop. No dependency outside what distributions already ship.

Next: a touchpad next to the keys, offline voice typing, and accounts kept in the system keyring. See the [roadmap](docs/ROADMAP.md).

TuxKeys is one of three siblings: [TuxVolt](https://github.com/ramosbiro/tuxvolt) controls the hardware, and [TuxGrip](https://github.com/ramosbiro/tuxgrip) sets up the built-in controllers of handhelds.

## License

[GPL-3.0-or-later](LICENSE). The word lists in `tuxkeys/words` are [CC BY-SA 4.0](tuxkeys/words/README.md). Not affiliated with any desktop, distribution or manufacturer.
