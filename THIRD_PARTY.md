# Third party software in the release builds

The program itself is under the MIT license (see `LICENSE`). The release files
also bundle the following, unmodified:

| Component | License | Source |
|---|---|---|
| [dfu-util](https://dfu-util.sourceforge.net/) | GPL-2.0-or-later | https://sourceforge.net/p/dfu-util/dfu-util/ |
| [libusb](https://libusb.info/) | LGPL-2.1-or-later | https://github.com/libusb/libusb |
| [Python](https://www.python.org/) | PSF | https://github.com/python/cpython |
| [Tcl/Tk](https://www.tcl-lang.org/) | Tcl/Tk license | https://www.tcl-lang.org/software/tcltk/download.html |
| [pyserial](https://github.com/pyserial/pyserial) | BSD-3-Clause | https://github.com/pyserial/pyserial |

The Linux AppImage also contains `libudev` (LGPL-2.1-or-later, from systemd) and
other unmodified libraries of Ubuntu 22.04, whose sources are available at
https://packages.ubuntu.com/.

The exact sources of dfu-util, libusb and libudev used for a release are attached
to it as `NanoVNA-third-party-sources-*.tar.gz`, together with the license texts.

dfu-util runs as a separate program. The bootloader of the
[PyInstaller](https://pyinstaller.org/) used for packaging carries an exception
that allows distributing the built programs under any license.
