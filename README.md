# nanovna-firmware-tool

> [!CAUTION]
> **Use at your own risk.** Flashing firmware can leave your device unusable.
> This software comes with no warranty of any kind, and the authors are not
> liable for any damage or data loss.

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

## Step by step

Before you start:

- Charge the device, and use a USB cable that carries data, not a charge-only one.
- Get a firmware file made for your exact model, for example from
  [DiSlord's releases](https://github.com/DiSlord/NanoVNA-D/releases) (H / H4) or
  [NanoRFE](https://nanorfe.com/nanovna-firmware.html) (V2 series).
- Start the program (see [Download](#download)) and pick your device in the
  **Model** list. The text under the list reminds you how to enter update mode.
- Do not unplug or switch off the device while the progress bar is moving.

### NanoVNA-H / H4

1. Plug the VNA into the computer's USB port and switch it on.
2. Enter DFU mode, either way:
   - **From the program:** press **Refresh**, choose the NanoVNA's port in
     **Serial port** (`/dev/ttyACM…` on Linux, `/dev/cu.usbmodem…` on macOS,
     `COM…` on Windows), then press **Enter DFU mode**.
   - **By hand:** switch the VNA off, hold the jog switch pushed in, and switch
     it on. Older hardware needs the BOOT0 jumper shorted instead.

   > **hugen79 firmware ([NanoVNA-H](https://github.com/hugen79/NanoVNA-H)) on
   > Windows:** DFU mode entered with the jog switch may not be detected. We
   > reproduced this several times; Linux was not tested. This worked instead:
   >
   > 1. Connect the VNA to the computer over USB.
   > 2. Choose **DFU** in the VNA's own menu.
   > 3. Switch the VNA off, **leaving the USB cable plugged in**.
   > 4. Switch it on again.
   > 5. Press **Check connection**. Leave **Serial port** empty.
3. Press **Check connection**. The log should show `DFU device: …` and the flash
   size (128 KiB or 256 KiB). On Windows this needs the WinUSB driver, see
   [Download](#download).
4. **Back up first:** press **Back up...**, choose where to save, and wait for
   `Backup done`. Keep both the `.bin` and the `.json` file.
5. Next to **Firmware**, press **Browse** and choose the new `.bin` or `.dfu` file.
6. Press **Flash**, read the question, and press **OK**.
7. Wait for `Flashing done`. The VNA restarts by itself; if it does not, switch
   it off and on (and remove the BOOT0 jumper if you used it).
8. Check the firmware version on the VNA, and calibrate it again if needed.

To go back to the old firmware, repeat steps 2–3, then choose your backup `.bin`
file in step 5 and flash it.

### NanoVNA V2 / V2 Plus / Plus4, LiteVNA

These cannot be backed up, so keep the vendor's file of your current firmware.

1. Plug the VNA into the computer's USB port and switch it off.
2. Enter bootloader mode:
   - **V2 series:** hold the left button while switching it on. The screen stays
     white.
   - **LiteVNA:** hold the jog switch pushed in while switching it on. The screen
     stays black.
3. Press **Refresh** and choose the VNA's port in **Serial port**.
4. Press **Check connection**. The log should show `Bootloader mode OK`.
5. Next to **Firmware**, press **Browse** and choose the `.bin` file.
6. Press **Flash**, read the question, and press **OK**.
7. Wait for `Flashing done`. The VNA reboots into the new firmware.
8. Calibrate it again if needed.

### NanoVNA-F / F V2

These cannot be backed up either.

1. Plug the VNA into the computer's USB port and switch it off.
2. Hold the middle button while switching it on. A USB drive appears on the
   computer; open it in your file manager if it is not mounted automatically.
3. Press **Refresh** and choose that drive in **Drive**.
4. Next to **Firmware**, press **Browse** and choose the `.bin` file. It is
   copied as `update.bin`. Fill in **update.all** only if the vendor's update
   instructions ask for it.
5. Press **Flash**, read the question, and press **OK**.
6. Wait for `Copy done`, then wait another 15 seconds.
7. Switch the VNA off and on.

### If something goes wrong

- **No port or DFU device shows up:** try another cable or USB port, check that
  the VNA is in the right mode, and press **Refresh**.
- **H / H4 with hugen79 firmware is not detected in DFU mode on Windows:** see the
  note at step 2 of [NanoVNA-H / H4](#nanovna-h--h4).
- **Flashing was interrupted:** enter DFU or bootloader mode again by hand and
  flash once more.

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
