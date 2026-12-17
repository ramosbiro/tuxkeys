# Security

TuxKeys creates a virtual keyboard through `/dev/uinput`. The udev rule it installs uses `uaccess`, so only the user of the active local session gets access, never remote or background users. Programs of that same user gain the same access, which is also what Steam's own rule grants.

## Logins

- Logins and passwords are kept only in the keyring of the system, through the Secret Service. Like in any keyring, programs of your own user can read it while it is unlocked.
- To offer to save one, TuxKeys remembers what was typed on its own keys in a password field, in memory, until the field is left or the question is answered. It never reads the text of a password field, only its length, to be sure of what it has. When in doubt, it does not ask.
- A login is offered only at the same scheme, host and port where it was saved. Right before typing, the field, its address and its focus are asked anew.
- Passwords typed in windows of the system (administrator, keyring, Wi-Fi) are never offered for saving.
- Passwords never go through the clipboard, to files, to logs or to the backup, and nothing is sent anywhere.
- The switch for Chrome and the like adds `--force-renderer-accessibility` to how they are opened. With it, programs of your own user that use the accessibility bus can read the pages, as they already can in Firefox. It is off until you turn it on.

Please report problems privately through [GitHub security advisories](https://github.com/ramosbiro/tuxkeys/security/advisories/new).
