#!/usr/bin/env python3
"""Builds a self-contained program with PyInstaller into dist/.

Linux: a folder (release/appimage.sh turns it into an AppImage),
macOS: an .app bundle, Windows: a single .exe. All of them include dfu-util.
"""

import hashlib
import io
import os
import shutil
import sys
import tarfile
import urllib.request

import PyInstaller.__main__

NAME = "nanovna-firmware-tool"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "build")

WINDOWS_DFU_URL = ("https://dfu-util.sourceforge.net/releases/"
                   "dfu-util-0.11-binaries.tar.xz")
WINDOWS_DFU_SHA256 = "6450de30a7dcd8d8c1273f43f0b153f054fd24d85f7f38296b1ad8edbd2ddb25"
WINDOWS_DFU_MEMBER = "dfu-util-0.11-binaries/win64/dfu-util-static.exe"


def dfu_util():
    """Path of the dfu-util binary to bundle."""
    if sys.platform != "win32":
        exe = shutil.which("dfu-util")
        if not exe:
            sys.exit("dfu-util must be installed on the build machine")
        return exe
    with urllib.request.urlopen(WINDOWS_DFU_URL, timeout=60) as response:
        archive = response.read()
    if hashlib.sha256(archive).hexdigest() != WINDOWS_DFU_SHA256:
        sys.exit("dfu-util download: checksum mismatch")
    exe = os.path.join(BUILD, "dfu-util.exe")
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar, open(exe, "wb") as out:
        shutil.copyfileobj(tar.extractfile(WINDOWS_DFU_MEMBER), out)
    return exe


def main():
    os.makedirs(BUILD, exist_ok=True)
    args = [
        os.path.join(ROOT, "nanovna_tool.py"),
        "--name", NAME, "--noconfirm", "--clean", "--windowed",
        "--distpath", os.path.join(ROOT, "dist"),
        "--workpath", BUILD, "--specpath", BUILD,
        "--add-binary", f"{dfu_util()}{os.pathsep}.",
    ]
    for source, target in (("LICENSE", "."), ("THIRD_PARTY.md", "."),
                           (os.path.join("release", "licenses"), "licenses")):
        args += ["--add-data", f"{os.path.join(ROOT, source)}{os.pathsep}{target}"]
    if sys.platform == "win32":
        args.append("--onefile")
    PyInstaller.__main__.run(args)


if __name__ == "__main__":
    main()
