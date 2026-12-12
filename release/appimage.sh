#!/bin/sh
# Turns dist/nanovna-firmware-tool (from build.py) into an AppImage.
# Usage: release/appimage.sh VERSION
set -eu
cd "$(dirname "$0")/.."
name=nanovna-firmware-tool
version=$1
appdir=build/AppDir
tool=build/appimagetool

if [ ! -x "$tool" ]; then
    curl -fsSL -o "$tool" \
        https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage
    echo "ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0  $tool" | sha256sum -c -
    chmod +x "$tool"
fi

rm -rf "$appdir"
mkdir -p "$appdir/usr/lib"
cp -a "dist/$name" "$appdir/usr/lib/$name"
ln -s "usr/lib/$name/$name" "$appdir/AppRun"
cp release/$name.desktop release/$name.svg "$appdir/"

# --appimage-extract-and-run: no FUSE needed on the build machine
ARCH=x86_64 "$tool" --appimage-extract-and-run "$appdir" \
    "dist/NanoVNA-Firmware-Tool-$version-x86_64.AppImage"
