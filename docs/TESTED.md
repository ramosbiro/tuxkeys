# Where TuxKeys has been tried

| System | Version | What was tried |
|---|---|---|
| Fedora KDE, Plasma 6.8 (Wayland) | 0.1.0 | Virtual machine, simulated touch: typing, accents, emoji, clipboard, split, floating and docking, adding a layout, settings |
| Fedora Workstation, GNOME (Wayland) | 0.1.0 | Virtual machine, simulated touch: typing, suggestions, emoji, clipboard, split, floating and docking, settings |
| Fedora KDE, Plasma 6.8 (Wayland) | 0.2.0 | Virtual machine, simulated touch: touchpad, pinching, turning, gestures of four fingers, keyboard over a full-screen window, window placed above the keyboard and back |
| Fedora Workstation, GNOME 51 (Wayland) | 0.2.0 | The same, with Ctrl and the wheel for the pinch; updating from an older package |
| Sway 1.9 (Wayland) | 0.2.0 | Simulated touch: touchpad, macros, opacity, voice typing in English and Portuguese with recorded speech, accounts in GNOME Keyring |
| Sway 1.9 (Wayland) | 0.1.0 | Simulated touch: all of the above, game mode over a full-screen window, latency |
| X11 with Openbox | 0.1.0 | Opening, layouts, settings |
| Debian 12 and 13, Ubuntu 22.04 and 24.04 | 0.2.0 | Updating from an older package, and the copy in the home folder, in a clean container |
| Debian 12 and 13, Ubuntu 22.04 and 24.04, Fedora 43 and 45, openSUSE Tumbleweed, Arch | 0.1.0 | Installing the package in a clean container, automatic tests, `tuxkeys doctor` |

Not tried yet: a physical touch screen, a real game, KWallet, updating on openSUSE and on immutable systems, Hyprland, COSMIC, SteamOS, Cinnamon. If you have one of them, please
[tell us how it went](https://github.com/ramosbiro/tuxkeys/issues/new/choose).

Known limits: login and lock screens belong to the desktop; SteamOS game mode (gamescope) does not accept panels from
other programs; layouts added from TuxKeys on Sway, Hyprland and X11 last until you log out.
