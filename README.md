# nanovna-firmware-tool

> [!CAUTION]
> **Use at your own risk.** Flashing firmware can leave your device unusable.
> This software comes with no warranty of any kind, and the authors are not
> liable for any damage or data loss. It has not yet been tested on real NanoVNA
> hardware.

A small desktop program for flashing and backing up NanoVNA firmware on Linux,
macOS and Windows.

<p align="center">
  <img src="assets/nanovnaft.png" alt="NanoVNA firmware tool window">
</p>

| Model | Flash | Backup | Method |
|---|---|---|---|
| NanoVNA-H / H4 | `.bin`, `.dfu` | yes, whole flash | STM32 USB DFU (`dfu-util`) |
| NanoVNA V2 / V2 Plus | `.bin` | no | serial bootloader |
| NanoVNA V2 Plus4 / Plus4 Pro | `.bin` | no | serial bootloader |
| LiteVNA 62 / 64 | `.bin` | no | serial bootloader |
| NanoVNA-F / F V2 | `update.bin`, `update.all` | no | copy to USB drive |

**Backup is only available on the H / H4 models.** The V2 and LiteVNA bootloaders
offer no read command, and the F series update drive does not expose the
firmware. To be able to go back on those, keep the vendor's firmware file.

## Download

Take the file for your system from the Releases page. Python, Tkinter, pyserial
and `dfu-util` are included, nothing else needs to be installed.

**Linux** (x86_64): make the AppImage executable and run it.

```sh
chmod +x NanoVNA-Firmware-Tool-*.AppImage
./NanoVNA-Firmware-Tool-*.AppImage
```

If it says the DFU device cannot be opened, or you get a permission error on the
serial port, your system lacks a udev rule or `dialout` group membership. An
AppImage cannot set those up.

**Windows** (x86_64): run the `.exe`. It is not signed, so SmartScreen may warn:
"More info" → "Run anyway". For the H / H4 only, once, with the device in DFU
mode: in [Zadig](https://zadig.akeo.ie/) select "STM32 BOOTLOADER" and install
the WinUSB driver.

**macOS**: unzip the file for your processor (`arm64` for Apple silicon,
`x86_64` for Intel). The app is not notarized, so macOS blocks the first start:
allow it under System Settings → Privacy & Security → "Open Anyway".

## Running from source

Requires Python 3.8+ with Tkinter, pyserial (`requirements.txt`), and `dfu-util`
on the PATH for the H / H4.

```sh
pip install -r requirements.txt
python3 nanovna_tool.py
```

## Making a release

GitHub Actions builds all platforms on every push, the files can be downloaded
from the workflow run. To publish them as a release, push a version tag:

```sh
git tag v1.0.0
git push origin v1.0.0
```

## License

[MIT](LICENSE). Licenses of the components bundled into the release builds:
[THIRD_PARTY.md](THIRD_PARTY.md).

## H / H4 backup and restore

A backup is a raw `.bin` image of the whole flash (firmware, settings,
calibration), with a `.json` file holding its checksum next to it. To restore,
choose the `.bin` file and press "Flash". It can also be written back without
this program:

```sh
dfu-util -a 0 -s 0x08000000:leave -D backup.bin
```

## File checks

Before flashing, the program checks that the file looks like firmware, that it
fits, and, where this can be read from the file, that it was linked for the
selected model. This is not complete protection: V2, V2 Plus and LiteVNA files
use the same address, and F series files cannot be checked at all. Choosing the
right model and file is up to you.
