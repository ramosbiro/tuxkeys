#!/bin/sh
# Applies the /dev/uinput permission right away, without a reboot
set -e
if [ -d /run/udev ]; then
    modprobe uinput 2>/dev/null || true
    udevadm control --reload 2>/dev/null || true
    udevadm trigger --sysname-match=uinput 2>/dev/null || true
fi
exit 0
