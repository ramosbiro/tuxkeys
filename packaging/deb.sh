#!/bin/sh
# Builds dist/tuxkeys_<version>_all.deb. Needs only dpkg-deb.
set -e
version=$1 root=build/deb
rm -rf "$root"; mkdir -p "$root/DEBIAN" dist
make -s install DESTDIR="$PWD/$root" PREFIX=/usr
gzip -9n "$root/usr/share/man/man1/tuxkeys.1"
install -Dm644 packaging/copyright "$root/usr/share/doc/tuxkeys/copyright"
gzip -9nc CHANGELOG.md > "$root/usr/share/doc/tuxkeys/NEWS.gz"
cat > "$root/DEBIAN/control" <<EOF
Package: tuxkeys
Version: $version
Architecture: all
Maintainer: Leandro Ramos <ramosbiro@users.noreply.github.com>
Installed-Size: $(du -sk "$root/usr" | cut -f1)
Depends: python3 (>= 3.10), python3-gi, python3-gi-cairo, gir1.2-gtk-3.0, gir1.2-pango-1.0, libxkbcommon0, xkb-data
Recommends: gir1.2-gtklayershell-0.1, gir1.2-atspi-2.0, x11-xkb-utils, wl-clipboard, xclip, fonts-noto-color-emoji, pkexec | policykit-1, pulseaudio-utils | alsa-utils
Section: x11
Priority: optional
Homepage: https://ramosbiro.github.io/tuxkeys/
Description: full on-screen keyboard with every key and every layout
 TuxKeys is a complete keyboard for touch screens, handhelds, tablets and PCs.
 It has function keys, arrows, Ctrl, Super, Alt and AltGr, draws any layout of
 the XKB database and follows the one the desktop is using. It works on Wayland
 and X11. It is also a touchpad and a gamepad on the screen, which games see
 as a real controller.
EOF
for step in postinst postrm; do install -m755 packaging/reload.sh "$root/DEBIAN/$step"; done
dpkg-deb --root-owner-group -Zxz --build "$root" "dist/tuxkeys_${version}_all.deb"
