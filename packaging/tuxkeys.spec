Name:           tuxkeys
Version:        %{tux_version}
Release:        1
Summary:        Full on-screen keyboard with every key and every layout
License:        GPL-3.0-or-later AND CC-BY-SA-4.0
URL:            https://ramosbiro.github.io/tuxkeys/
Source0:        tuxkeys-%{version}.tar.gz
BuildArch:      noarch
BuildRequires:  make
Requires:       python3 >= 3.10
# openSUSE splits PyGObject and the typelibs, and names them differently
Requires:       python3-gobject
Requires:       (python3-gobject-Gdk if openSUSE-release)
Requires:       (typelib-1_0-Gtk-3_0 if openSUSE-release else gtk3)
Requires:       (python3-gobject-cairo if openSUSE-release else python3-cairo)
Requires:       (libxkbcommon0 if openSUSE-release else libxkbcommon)
Requires:       xkeyboard-config
Recommends:     (typelib-1_0-GtkLayerShell-0_1 if openSUSE-release else gtk-layer-shell)
Recommends:     setxkbmap
Recommends:     wl-clipboard
Recommends:     xclip
Recommends:     polkit
Recommends:     (pulseaudio-utils or alsa-utils)
Recommends:     (noto-coloremoji-fonts if openSUSE-release else google-noto-color-emoji-fonts)

%global __python %{nil}
%global __brp_python_bytecompile %{nil}

%description
TuxKeys is a complete keyboard for touch screens, handhelds, tablets and PCs.
It has function keys, arrows, Ctrl, Super, Alt and AltGr, draws any layout of
the XKB database and follows the one the desktop is using. It works on Wayland
and X11. It is also a touchpad and a gamepad on the screen, which games see
as a real controller.

%prep
%setup -q

%install
make install DESTDIR=%{buildroot} PREFIX=/usr

%post
%include %{_sourcedir}/reload.sh

%postun
%include %{_sourcedir}/reload.sh

%files
%license LICENSE
%doc README.md CHANGELOG.md
/usr/bin/tuxkeys
/usr/share/tuxkeys
/usr/share/applications/*.desktop
/usr/share/icons/hicolor/scalable/apps/*.svg
/usr/share/icons/hicolor/symbolic/apps/*.svg
/usr/share/metainfo/*.xml
/usr/share/man/man1/tuxkeys.1*
/usr/share/polkit-1/actions/io.github.ramosbiro.TuxKeys.policy
/usr/lib/udev/rules.d/60-tuxkeys.rules
/usr/lib/modules-load.d/tuxkeys.conf
