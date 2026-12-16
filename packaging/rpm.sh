#!/bin/sh
# Builds dist/tuxkeys-<version>-1.noarch.rpm. Needs rpmbuild.
set -e
version=$1 top=$PWD/build/rpm
rm -rf "$top"; mkdir -p "$top/SOURCES"
cp "dist/tuxkeys-$version.tar.gz" packaging/reload.sh "$top/SOURCES/"
rpmbuild -bb --nodeps --define "_topdir $top" --define "tux_version $version" packaging/tuxkeys.spec
cp "$top"/RPMS/noarch/*.rpm dist/
