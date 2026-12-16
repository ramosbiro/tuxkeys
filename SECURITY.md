# Security

TuxKeys creates a virtual keyboard through `/dev/uinput`. The udev rule it installs uses `uaccess`, so only the user of the active local session gets access, never remote or background users. Programs of that same user gain the same access, which is also what Steam's own rule grants.

Please report problems privately through [GitHub security advisories](https://github.com/ramosbiro/tuxkeys/security/advisories/new).
