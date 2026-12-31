# Where TuxKeys has been tried

| System | Version | What was tried |
|---|---|---|
| Fedora KDE, Plasma 6.8 (Wayland) | 0.1.0 | Virtual machine, simulated touch: typing, accents, emoji, clipboard, split, floating and docking, adding a layout, settings |
| Fedora Workstation, GNOME (Wayland) | 0.1.0 | Virtual machine, simulated touch: typing, suggestions, emoji, clipboard, split, floating and docking, settings |
| Lenovo Legion Go, Bazzite 45, Plasma 6.8 (Wayland), desktop mode | 0.3.2 | The first real touch screen: keyboard, gamepad over Steam Big Picture, editing and settings, by a person. What they found is fixed in 0.3.3 |
| Fedora KDE, Plasma 6.8 (Wayland) | 0.4.0 | Virtual machine, simulated touch, Firefox 158 and KWallet: saving, filling in five times in a row, updating a password, creating the wallet |
| Sway 1.9 (Wayland) | 0.4.0 | Chrome 156 with the accessibility option: two accounts of a site, updating, a locked keyring (simulated) |
| Fedora KDE, Plasma 6.8 (Wayland) | 0.3.4 | Virtual machine, simulated touch: resizing a docked keyboard with the settings open, where 0.3.3 ran away to the largest size; the small floating layout |
| Sway 1.9 (Wayland) | 0.3.4 | Updating from 0.3.3 with a slow connection: progress, Install, and the new version running; resizing |
| Fedora KDE, Plasma 6.8 (Wayland) | 0.3.3 | Virtual machine: settings above the keyboard, ordinary windows beside and above the gamepad and back, named layouts, themes |
| Fedora KDE, Plasma 6.8 (Wayland) | 0.3.0 | Virtual machine, simulated touch: gamepad over a full-screen window with several fingers at once, touches outside it reaching the window, at the sides and below, menu, editing, keyboard and back |
| Fedora Workstation, GNOME 51 (Wayland) | 0.3.0 | The same; four fingers moving at once are not taken by the gestures of the desktop |
| Sway 1.9 (Wayland) | 0.3.0 | The same, plus every button read by SDL 2.32 as an "Xbox 360 Controller", vibration, and 300 touches: none lost, median of 0.24 ms from touch to button |
| Fedora KDE, Plasma 6.8 (Wayland) | 0.2.1 | Virtual machine, simulated touch: touchpad, pinching, turning, gestures of four fingers, keyboard over a full-screen window, window placed above the keyboard and back |
| Fedora Workstation, GNOME 51 (Wayland) | 0.2.1 | The same, with Ctrl and the wheel for the pinch; updating from an older package |
| Sway 1.9 (Wayland) | 0.2.1 | Simulated touch: touchpad, macros, opacity, voice typing in English and Portuguese with recorded speech, accounts in GNOME Keyring |
| Sway 1.9 (Wayland) | 0.1.0 | Simulated touch: all of the above, game mode over a full-screen window, latency |
| X11 with Openbox | 0.1.0 | Opening, layouts, settings |
| Debian 12 and 13, Ubuntu 22.04 and 24.04 | 0.2.1 | Updating from an older package, and the copy in the home folder, in a clean container |
| Debian 12 and 13, Ubuntu 22.04 and 24.04, Fedora 43 and 45, openSUSE Tumbleweed, Arch | 0.1.0 | Installing the package in a clean container, automatic tests, `tuxkeys doctor` |

Not tried yet: a whole game, the quick menu of Steam, updating on openSUSE and on immutable systems, Hyprland, COSMIC, SteamOS, Cinnamon. If you have one of them, please
[tell us how it went](https://github.com/ramosbiro/tuxkeys/issues/new/choose).

Known limits: login and lock screens belong to the desktop; over a game, in the game mode of Steam, the keyboard needs remote
debugging already on and InputPlumber (since 0.5.0, not tried yet on many devices); layouts added from TuxKeys on Sway, Hyprland and X11 last until you log out.
