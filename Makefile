PREFIX  ?= /usr/local
DESTDIR ?=
UDEVDIR ?= /usr/lib/udev/rules.d
MODDIR  ?= /usr/lib/modules-load.d
DATADIR  = $(PREFIX)/share
ID       = io.github.ramosbiro.TuxKeys
VERSION := $(shell sed -n 's/^__version__ = "\(.*\)"/\1/p' tuxkeys/__init__.py)
APP      = $(DESTDIR)$(DATADIR)/tuxkeys/tuxkeys
PYTHON  ?= /usr/bin/python3

.PHONY: check install install-user uninstall-user deb rpm dist clean

check:
	$(PYTHON) -m unittest discover -s tests

install:
	install -d $(APP)/i18n
	install -m644 tuxkeys/*.py tuxkeys/emoji.json $(APP)/
	install -m644 tuxkeys/i18n/*.py tuxkeys/i18n/*.json $(APP)/i18n/
	install -d $(APP)/words
	install -m644 tuxkeys/words/*.py tuxkeys/words/*.gz tuxkeys/words/README.md $(APP)/words/
	install -d $(DESTDIR)$(PREFIX)/bin
	sed 's|@datadir@|$(DATADIR)|' data/tuxkeys.in > $(DESTDIR)$(PREFIX)/bin/tuxkeys
	chmod 755 $(DESTDIR)$(PREFIX)/bin/tuxkeys
	install -Dm644 data/$(ID).desktop $(DESTDIR)$(DATADIR)/applications/$(ID).desktop
	install -Dm644 data/$(ID).svg $(DESTDIR)$(DATADIR)/icons/hicolor/scalable/apps/$(ID).svg
	install -Dm644 data/$(ID)-symbolic.svg $(DESTDIR)$(DATADIR)/icons/hicolor/symbolic/apps/$(ID)-symbolic.svg
	install -Dm644 data/$(ID).Gamepad.desktop $(DESTDIR)$(DATADIR)/applications/$(ID).Gamepad.desktop
	install -Dm644 data/$(ID).Gamepad.svg $(DESTDIR)$(DATADIR)/icons/hicolor/scalable/apps/$(ID).Gamepad.svg
	install -Dm644 data/$(ID).Gamepad-symbolic.svg $(DESTDIR)$(DATADIR)/icons/hicolor/symbolic/apps/$(ID).Gamepad-symbolic.svg
	install -Dm644 data/$(ID).metainfo.xml $(DESTDIR)$(DATADIR)/metainfo/$(ID).metainfo.xml
	install -Dm644 data/tuxkeys.1 $(DESTDIR)$(DATADIR)/man/man1/tuxkeys.1
ifndef NO_SYSTEM
	install -Dm644 data/60-tuxkeys.rules $(DESTDIR)$(UDEVDIR)/60-tuxkeys.rules
	install -Dm644 data/tuxkeys.conf $(DESTDIR)$(MODDIR)/tuxkeys.conf
	sed 's|@datadir@|$(DATADIR)|' data/install-update.in > $(DESTDIR)$(DATADIR)/tuxkeys/install-update
	chmod 755 $(DESTDIR)$(DATADIR)/tuxkeys/install-update
	install -d $(DESTDIR)$(DATADIR)/polkit-1/actions
	sed 's|@datadir@|$(DATADIR)|' data/$(ID).policy.in > $(DESTDIR)$(DATADIR)/polkit-1/actions/$(ID).policy
endif

# Only your home folder, for read-only systems. /dev/uinput access must already exist (SteamOS and Bazzite grant it).
install-user:
	$(MAKE) install PREFIX=$(HOME)/.local NO_SYSTEM=1
	sed -i 's|^Exec=tuxkeys|Exec=$(HOME)/.local/bin/tuxkeys|' $(HOME)/.local/share/applications/$(ID).desktop $(HOME)/.local/share/applications/$(ID).Gamepad.desktop

uninstall-user:
	rm -rf $(HOME)/.local/share/tuxkeys
	rm -f $(HOME)/.local/bin/tuxkeys $(HOME)/.local/share/applications/$(ID).desktop $(HOME)/.local/share/icons/hicolor/scalable/apps/$(ID).svg $(HOME)/.local/share/icons/hicolor/symbolic/apps/$(ID)-symbolic.svg \
	      $(HOME)/.local/share/applications/$(ID).Gamepad.desktop $(HOME)/.local/share/icons/hicolor/scalable/apps/$(ID).Gamepad.svg $(HOME)/.local/share/icons/hicolor/symbolic/apps/$(ID).Gamepad-symbolic.svg \
	      $(HOME)/.local/share/metainfo/$(ID).metainfo.xml $(HOME)/.local/share/man/man1/tuxkeys.1 $(HOME)/.config/autostart/$(ID).desktop

dist:
	mkdir -p dist
	tar czf dist/tuxkeys-$(VERSION).tar.gz --exclude=__pycache__ --transform 's|^|tuxkeys-$(VERSION)/|' tuxkeys data tests packaging Makefile LICENSE README.md README.pt-BR.md CHANGELOG.md

deb: ; packaging/deb.sh $(VERSION)
rpm: dist ; packaging/rpm.sh $(VERSION)

clean: ; rm -rf dist build
