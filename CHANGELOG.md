# Changelog

This project follows [semantic versioning](https://semver.org).

## 0.7.0 (2027-01-01)

- **The keyboard follows the finger, like on a phone**, in KDE Plasma 6 on Wayland. A text field that is touched shows it, and anything that takes the cursor out of the field hides it. A program that opens with the cursor already in a field no longer brings the keyboard, and neither does a click of the mouse.
- **Enter hides it** where there is a single line, as in a search or an address. In a text of many lines and in a terminal it stays.
- A new touch on the same field shows it again.
- KWin is the one that tells when a field is in use and if it was a finger. TuxKeys registers itself there as the keyboard of the screen while this option is on, and gives the previous one back when it is off. Input methods such as Fcitx and IBus are left as they are.
- Programs that say nothing to KWin, and the other desktops, go on as before through the accessibility bus, now also without opening by itself when a window opens.

## 0.6.2 (2027-01-01)

- **The keyboard no longer stays under the start menu** in KDE Plasma 6 on Wayland: it is above the menus of the panel.
- **The window in use makes room for the keyboard** there: it moves up, and gets shorter when it does not fit. It goes back to its place and size when the keyboard is hidden. Full-screen windows stay as they are. This follows the option that keeps the other windows out of the keyboard.
- When the keyboard opens by itself, TuxKeys asks the program to show the field that was touched. Not every program obeys.

## 0.6.1 (2027-01-01)

- The icon in the notification area has its drawing also in a copy in the home folder that was updated by itself. It was showing the colorful icon of the menu.

## 0.6.0 (2027-01-01)

- **Icon in the notification area**, beside the clock: a touch shows or hides the keyboard. The right button opens a short menu with the keyboard, the gamepad and the settings. Turn it on in Settings, Keys, the first option. TuxKeys then waits in the background from the login on.
- The icon follows the colors of the panel. It works in KDE Plasma and in the other desktops that show these icons; GNOME needs the AppIndicator extension, and the settings have the link there.
- "Show when a text field is touched" is now beside it, at the top of the page.

## 0.5.4 (2026-12-31)

- Clearer wording in Portuguese.

## 0.5.3 (2026-12-30), test build

- The border of the key that hides the keyboard follows the color chosen for borders. Without one, it keeps the accent of the theme.

## 0.5.2 (2026-12-30), test build

- The key that hides the keyboard is now in the corner, beside the right arrow and below Page Down, always with a border. The menu key took its old place.
- "Up" stands exactly on "down", and both Shift keys have the same width (not in the Japanese keyboard). Tab, Caps and the left Shift are a little narrower.

## 0.5.1 (2026-12-19)

- **Get test builds**, in Settings, About and updates, off by default. When on, the search also finds test builds and installs them like any other version, with the same SHA-256 check.

## 0.5.0 (2026-12-19)

In the game mode of Steam (gamescope), the keyboard button opens TuxKeys above the game, in place of the keyboard of Steam:

- Moved with the gamepad, as the keyboard of Steam: the directional pad or the stick moves the mark, A types (held: accents), B closes, X erases, Y is space, L2 is shift, R2 or Menu is enter, L1 and R1 move the cursor, L3 is caps lock. While it is open, the game does not see the gamepad; on closing it gets it back as it was.
- A choice in Settings, Keys: TuxKeys or the keyboard of Steam. It takes effect at once. The side menus of Steam keep its own keyboard.
- The keys drawn follow the layout gamescope was started with.
- From the shortcut in Steam, TuxKeys opens only its settings, full screen and large enough to touch.
- It needs Steam with remote debugging on, as Decky Loader leaves it, and InputPlumber for the gamepad. Without them nothing changes. TuxKeys never turns them on. If TuxKeys stops, the keyboard of Steam comes back within seconds.

## 0.4.0 (2026-12-16)

Logins filled in, like on a phone:

- Sign in to a site and the bar asks whether to save the login. Next time, touch the field and the accounts of that site are in the bar: one touch fills in login and password. Several accounts for a site, sites with the login on one page and the password on the next, and a question when the password has changed.
- The accounts page of the settings is now a manager: by site, with search, to see, change, remove or add.
- A login is offered only at the exact address where it was saved, and everything stays in the keyring of the system.
- It works in Firefox as it is. For Chrome, Edge, Brave and the like there is a switch in the same page.
- Suggestions of words rest while a password is typed.
- A desktop too busy to answer could leave the keyboard open but out of sight. It now opens again by itself.

## 0.3.7 (2026-12-16)

- The settings tell that the gamepad icon in the menu opens this same program.

## 0.3.6 (2026-12-16)

- Themes of your own: letters and numbers, symbols and special keys have each their colors, for the key, the letter and the border. What you do not choose follows the letters, so nothing changes in the themes you have.

## 0.3.5 (2026-12-16)

- The opacity is obeyed at once everywhere: in game mode, with the keyboard docked or floating, and from the tools, where the keys come back to show the change.
- Its button has three controls: the whole keyboard, the keys and the background, each down to zero. Solid keys over a clear background, for instance.
- Borders stay bright when the keys fade away, and so does the light of the game keys.

## 0.3.4 (2026-12-16)

- Updates can be seen: a bar shows the download with its percentage, and the Install button appears when it ends. While it looks or installs, the bar moves too.
- It looks for a new version every few hours, not once a day.
- After an update, a notification says which version you have.
- Resizing a docked keyboard with a finger is steady: it used to flicker and grow on its own on some desktops.
- The touchpad has a button next to the clipboard, to show and hide it with one touch.
- The button that hides the keyboard is always there, in the small layouts too.

## 0.3.3 (2026-12-16)

After the first tests on a real handheld:

- Gamepad: buttons as large as the real ones, measured in centimeters, with one slider that resizes all of them.
- Gamepad: layouts with a name. Save the one on the screen, choose another with a touch, rename, remove; the original is always there.
- Gamepad: at the sides or below, any window makes room for it, not only full-screen ones, and the opacity works there too.
- Gamepad: system buttons and its menu are small and at the bottom. Its settings open in front of it, and it comes back afterwards.
- Themes of your own: touch + to make one from what is on the screen, give it a name, and everything you change stays in it. Photos as background are copied, so they never go missing, and are in the backup.
- The settings take the room above the keyboard, with a border, so that you see what changes.
- Every panel has the button that hides the keyboard, and the stickers are among the tools.

## 0.3.2 (2026-12-16)

- A new version never comes in while the keyboard or the gamepad is open: it waits until both are closed, or until the session ends.
- Settings, About has a button to look for a new version now and install it.
- Without internet, it looks again in an hour instead of the next day.
- The icon of the gamepad just closes it, even when it was opened from the keyboard.
- A plain icon of the gamepad for panels.

## 0.3.1 (2026-12-16)

- The icon of the gamepad closes it on the second touch, without opening the keyboard.
- A copy in the home folder starts with the session wherever the desktop looks for programs.

## 0.3.0 (2026-12-16)

- A gamepad on the screen, seen by games as an Xbox 360 controller: over the game, at its sides or below it.
- Every control can be moved, resized, duplicated, removed and added, and does anything: commands of the gamepad, the mouse and the keyboard, together or as a macro, held, switched or repeated.
- Two styles of directional pad, letters of three families, colors and opacity of its own, floating sticks, dead zone and precision, click of the stick with a tap.
- Sticks that move the mouse or press keys, for games without support for controllers.
- The vibration of the game shows on the screen.
- A layout for each game.

## 0.2.1 (2026-12-16)

- Touchpad beside the keys: clicks by halves, dragging, scrolling, pinching, gestures of three and four fingers, a wheel that keeps turning, fine aim, and eight buttons for keys or macros.
- The keyboard can stay above full-screen games, with its own opacity, or the game can be placed above the keyboard.
- Voice typing in 31 languages, recognized on the computer itself.
- Accounts: logins and passwords from the keyring of the system, typed and never copied.
- A color for the game mode alone.
- TuxKeys keeps itself up to date. It asks GitHub once a day; Settings, About turns it off.
- Long texts written by the keyboard itself, such as voice typing, no longer lose letters in slow programs.

## 0.1.0 (2026-12-16)

First public version.

- Complete keyboard: F1 to F12, arrows, Ctrl, Super, Alt, AltGr, Home, End, PgUp, PgDn, Ins and Del.
- Every layout of the XKB database, in five physical shapes: ANSI, ISO, ABNT2, JIS and KS.
- Follows, switches and adds layouts on Plasma, GNOME, Sway, Hyprland and X11.
- Word suggestions in more than 40 languages, offline, with a personal dictionary.
- Full width, top, floating, split for two thumbs and one-handed; docks at the edges and resizes from the corners.
- All Unicode 18 emoji with skin tones and favorites, and your own stickers.
- Clipboard history with pictures and pinned copies.
- Text editing panel, accents by holding a letter, cursor by swiping the space bar.
- Game mode.
- Twelve themes, every color, gradient or picture background, shapes and fonts.
- Backup and restore in one file.
- Interface in 81 languages.
- Packages for the Debian and Fedora families, and a PKGBUILD for Arch.
