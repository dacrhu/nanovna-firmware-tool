#!/bin/sh
# Collects the source of the (L)GPL components bundled into this platform's
# build, to be published next to the binaries.
# Usage: release/sources.sh PLATFORM
set -eu
cd "$(dirname "$0")/.."
platform=$1
dir=build/third-party-sources
rm -rf "$dir"
mkdir -p "$dir" dist
cp -r LICENSE THIRD_PARTY.md release/licenses "$dir/"

case $(uname -s) in
Linux)
    # needs deb-src entries in the apt sources
    (cd "$dir" && apt-get source --download-only -q dfu-util libusb-1.0 systemd)
    ;;
Darwin)
    brew fetch --build-from-source dfu-util libusb
    for formula in dfu-util libusb; do
        cp "$(brew --cache --build-from-source "$formula")" "$dir/"
    done
    ;;
*)
    # Windows: the versions named in the README of the dfu-util binaries
    curl -fsSL -o "$dir/dfu-util-0.11.tar.gz" \
        https://dfu-util.sourceforge.net/releases/dfu-util-0.11.tar.gz
    curl -fsSL -o "$dir/libusb-1a90627.tar.gz" \
        https://github.com/libusb/libusb/archive/1a90627.tar.gz
    ;;
esac

tar -czf "dist/NanoVNA-third-party-sources-$platform.tar.gz" -C build third-party-sources
