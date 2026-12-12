"""NanoVNA firmware backup and flashing, without the GUI."""

import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from datetime import datetime

import serial
from serial.tools import list_ports

FLASH_BASE = 0x08000000
DFU_ID = "0483:df11"


class ToolError(Exception):
    """An error that can be shown to the user."""


# --- firmware files ---------------------------------------------------------

def read_dfuse(data):
    """Elements of a .dfu (DfuSe) file: [(address, data), ...]."""
    try:
        elements = []
        pos = 11  # file prefix
        for _ in range(data[10]):
            count = struct.unpack_from("<I", data, pos + 270)[0]
            pos += 274  # target prefix
            for _ in range(count):
                address, size = struct.unpack_from("<II", data, pos)
                chunk = data[pos + 8:pos + 8 + size]
                if len(chunk) != size:
                    raise ToolError("Truncated .dfu file.")
                elements.append((address, chunk))
                pos += 8 + size
    except (struct.error, IndexError):
        raise ToolError("Corrupt .dfu file.")
    if not elements:
        raise ToolError("Empty .dfu file.")
    return elements


def link_base(image):
    """The flash address the image was linked for, or None if unknown.

    The startup code's literal pool holds the flash address, RAM start and RAM
    end of the .data section next to each other (the order depends on the
    compiler). .data sits at the end of the image, which gives the base address.
    """
    words = struct.unpack_from("<%dI" % (len(image) // 4), image)
    found = set()
    for first, second, end in zip(words, words[1:], words[2:]):
        for load, start in ((first, second), (second, first)):
            if not (FLASH_BASE < load < FLASH_BASE + 0x100000
                    and 0x20000000 <= start < end <= 0x20020000):
                continue
            for base in (0x08000000, 0x08004000, 0x08008000):
                if 0 <= base + len(image) - (load + end - start) <= 16:
                    found.add(base)
    return found.pop() if len(found) == 1 else None


def check_vectors(image):
    """Rejects anything that is certainly not Cortex-M firmware."""
    if len(image) < 1024:
        raise ToolError("The file is too small to be firmware.")
    stack, reset = struct.unpack_from("<II", image)
    if not (0x10000000 <= stack <= 0x20020000 and reset & 1
            and FLASH_BASE <= reset < FLASH_BASE + 0x100000):
        raise ToolError("The file does not start with a valid vector table. "
                        "It is not a raw .bin firmware.")


def write_sidecar(path, data, model):
    info = {
        "model": model,
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "created": datetime.now().isoformat(timespec="seconds"),
    }
    with open(path + ".json", "w") as f:
        json.dump(info, f, indent=2)


def check_sidecar(path, data):
    """If the file has a backup description, verifies its integrity."""
    try:
        with open(path + ".json") as f:
            expected = json.load(f)["sha256"]
    except FileNotFoundError:
        return
    except (OSError, ValueError, KeyError):
        raise ToolError("The .json file next to the backup is unreadable.")
    if hashlib.sha256(data).hexdigest() != expected:
        raise ToolError("The file does not match the checksum taken at backup time.")


# --- NanoVNA-H / H4: STM32 USB DFU ------------------------------------------

def find_dfu_util():
    """The dfu-util next to the program (release builds bundle it), else PATH."""
    here = os.path.dirname(os.path.abspath(__file__))
    exe = shutil.which("dfu-util", path=here) or shutil.which("dfu-util")
    if not exe:
        hint = {"win32": "download it and put dfu-util.exe into the program folder",
                "darwin": "brew install dfu-util"}.get(
                    sys.platform, "install it with your package manager")
        raise ToolError(f"dfu-util not found: {hint}.")
    return exe


def _run_dfu_util(args, log, progress):
    exe = find_dfu_util()
    proc = subprocess.Popen([exe, *args], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT,
                            env={**os.environ, "LC_ALL": "C"},
                            # no console window popping up on Windows
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    output, line = [], b""
    while True:
        char = proc.stdout.read(1)
        if char in (b"\r", b"\n", b""):
            text = line.decode(errors="replace").strip()
            line = b""
            if text:
                percent = re.search(r"(\d+)%", text)
                if percent:
                    progress(int(percent.group(1)))
                else:
                    output.append(text)
            if not char:
                break
        else:
            line += char
    code = proc.wait()
    text = "\n".join(output)
    if code:
        log(text)
    return code, text


def parse_dfu_list(text):
    """From `dfu-util -l` output: {device path: flash size in bytes}."""
    devices = {}
    pattern = (r'Found DFU: \[0483:df11\].*?path="([^"]*)".*?'
               r'name="@Internal Flash\s*/0x08000000/([^"/]+)')
    for path, sectors in re.findall(pattern, text):
        size = 0
        for count, unit_size, unit in re.findall(r"(\d+)\*(\d+)\s*([KM ])", sectors):
            factor = {"K": 1024, "M": 1024 * 1024, " ": 1}[unit]
            size += int(count) * int(unit_size) * factor
        if size:
            devices[path] = size
    return devices


def dfu_probe(log):
    code, text = _run_dfu_util(["-l"], log, lambda _: None)
    devices = parse_dfu_list(text)
    if not devices:
        hint = ""
        if sys.platform == "win32":
            hint = " On Windows the WinUSB driver is also required (Zadig, see README)."
        elif f"Cannot open DFU device {DFU_ID}" in text:
            hint = " The device is visible but cannot be opened (permissions, see README)."
        raise ToolError("No STM32 DFU device found. Put it into DFU mode." + hint)
    if len(devices) > 1:
        raise ToolError("Several DFU devices are connected, leave only one.")
    path, size = devices.popitem()
    log(f"DFU device: USB {path}, flash: {size // 1024} KiB")
    return path, size


def dfu_backup(target, log, progress):
    path, size = dfu_probe(log)
    reads = []
    with tempfile.TemporaryDirectory() as tmp:
        for attempt in (1, 2):
            log(f"Reading flash ({attempt}/2)...")
            name = os.path.join(tmp, f"read{attempt}.bin")
            code, _ = _run_dfu_util(
                ["-d", DFU_ID, "-p", path, "-a", "0",
                 "-s", f"0x{FLASH_BASE:08x}:{size}", "-U", name], log, progress)
            if code:
                raise ToolError("Reading failed (the chip may be read "
                                "protected). See the log for details.")
            with open(name, "rb") as f:
                reads.append(f.read())
    data = reads[0]
    if len(data) != size or data != reads[1]:
        raise ToolError("The two reads differ or are incomplete, the backup is not reliable.")
    if data == data[:1] * size:
        raise ToolError("The flash read back blank or read protected, not saving it.")
    with open(target, "wb") as f:
        f.write(data)
    write_sidecar(target, data, f"NanoVNA-H ({size // 1024} KiB)")
    log(f"Backup done: {target} ({size} bytes)")


def dfu_prepare(source, flash_size):
    """Checks the file. Returns (dfu-util arguments, warnings)."""
    with open(source, "rb") as f:
        data = f.read()
    check_sidecar(source, data)
    if data[:5] == b"DfuSe":
        elements = read_dfuse(data)
        for address, chunk in elements:
            if not FLASH_BASE <= address <= FLASH_BASE + flash_size - len(chunk):
                raise ToolError("The .dfu file does not fit into the device's flash.")
        image = b"".join(chunk for _, chunk in elements)
        start = min(elements)
        args = ["-D", source]
    else:
        image = data
        start = (FLASH_BASE, data)
        args = ["-s", f"0x{FLASH_BASE:08x}:leave", "-D", source]
        if len(data) > flash_size:
            raise ToolError(f"The file ({len(data)} bytes) is larger than the "
                            f"device's flash ({flash_size} bytes).")
    if start[0] != FLASH_BASE:
        raise ToolError("The firmware does not target the start of flash.")
    check_vectors(start[1])
    if link_base(start[1]) not in (None, FLASH_BASE):
        raise ToolError("This is bootloader based (V2 / LiteVNA) firmware, not H / H4.")

    warnings = []
    is_h4_image = b"NanoVNA-H 4" in image
    if is_h4_image and flash_size <= 128 * 1024:
        raise ToolError("This is H4 firmware, but the connected device is an H "
                        "(128 KiB).")
    if not is_h4_image and flash_size > 128 * 1024:
        warnings.append("The file has no H4 identifier. Check that it is meant for the H4!")
    return args, warnings


def dfu_flash(path, args, log, progress):
    log("Flashing over DFU...")
    code, text = _run_dfu_util(["-d", DFU_ID, "-p", path, "-a", "0", *args],
                               log, progress)
    # After ":leave" the device reboots immediately, so dfu-util may report an
    # error even though the download went fine.
    if code and "File downloaded successfully" not in text:
        raise ToolError("Flashing failed, see the log. The device can be put into "
                        "DFU mode again and reflashed.")
    log("Flashing done. If the device does not restart, power cycle it.")


def h_enter_dfu(port, log):
    """Switches running H / H4 firmware into DFU mode via the serial console."""
    with serial.Serial(port, 115200, timeout=1, write_timeout=2) as ser:
        ser.write(b"\rreset dfu\r")
        ser.flush()
        time.sleep(0.5)
    log("'reset dfu' sent. It worked if the screen shows a DFU message.")


# --- NanoVNA V2 / LiteVNA: serial bootloader ---------------------------------

BOOTLOADER_WRITE_ADDRESS = 0x08004000  # official tools send this for every model
ACK = b"2"


def serial_ports():
    """Serial ports, the ones looking like a NanoVNA first."""
    known = {(0x04B4, 0x0008), (0x0483, 0x5740)}
    ports = [p for p in list_ports.comports() if p.vid is not None]
    ports.sort(key=lambda p: ((p.vid, p.pid) not in known, p.device))
    return [p.device for p in ports]


def _open_bootloader(port):
    ser = serial.Serial(port, 115200, timeout=0.2, write_timeout=5)
    try:
        ser.read(4096)
        ser.timeout = 3
        ser.write(bytes(8))  # reset the protocol
        ser.write(b"\x10\xf0\x10\xf3\x10\xf4")
        reply = ser.read(3)
        if len(reply) != 3:
            raise ToolError("The device does not respond. Is this the right port?")
        if reply[1] != 0xFF:
            raise ToolError("The device is not in bootloader mode.")
    except BaseException:
        ser.close()
        raise
    return ser, reply


def serial_probe(port, log):
    ser, reply = _open_bootloader(port)
    ser.close()
    log(f"Bootloader mode OK (variant {reply[0]}, version {reply[2]}).")


def serial_prepare(source, expected_base):
    """Checks the file. Returns (image, warnings)."""
    with open(source, "rb") as f:
        image = f.read()
    check_vectors(image)
    if len(image) > 256 * 1024 - 0x4000:
        raise ToolError("The file is larger than the device's firmware area.")
    base = link_base(image)
    if base is not None and base != expected_base:
        raise ToolError(f"This firmware was built for 0x{base:08x}, the selected "
                        f"model needs 0x{expected_base:08x}. Wrong file or "
                        "wrong model.")
    warnings = []
    if base is None:
        warnings.append("Could not determine which model this file was built for.")
    return image, warnings


def serial_flash(port, image, log, progress):
    ser, _ = _open_bootloader(port)
    with ser:
        # The trailing 0xFF bytes are needed because the bootloader only writes
        # complete 4 byte words.
        data = image + b"\xff" * (-len(image) % 4 + 8)
        ser.write(b"\x22\xe0" + BOOTLOADER_WRITE_ADDRESS.to_bytes(4, "little"))
        log("Flashing through the serial bootloader...")
        for offset in range(0, len(data), 1200):
            block = data[offset:offset + 1200]
            command = bytearray()
            for i in range(0, len(block), 255):
                part = block[i:i + 255]
                command += bytes((0x28, 0xE4, len(part))) + part
            command.append(0x0D)  # ask for an ack once the block is written
            ser.write(command)
            if ser.read(1) != ACK:
                raise ToolError("No ack, flashing was interrupted. Restart in bootloader "
                                "mode and flash again.")
            progress(min(100, (offset + len(block)) * 100 // len(data)))
        log("Flashing done, rebooting...")
        try:
            ser.write(b"\x20\xef\x5e")
            ser.flush()
        except (OSError, serial.SerialException):
            pass  # the port may vanish because of the reboot


# --- NanoVNA-F / F V2: copy to USB drive -------------------------------

def mounted_drives():
    """Mounted (on Windows: removable) drives."""
    if sys.platform == "win32":
        import ctypes
        removable = 2
        return [f"{letter}:\\" for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                if ctypes.windll.kernel32.GetDriveTypeW(f"{letter}:\\") == removable]
    if sys.platform == "darwin":
        roots = ["/Volumes"]
    else:
        user = os.environ.get("USER", "")
        roots = [f"/run/media/{user}", f"/media/{user}", "/media"]
    drives = set()
    for root in roots:
        if os.path.isdir(root):
            drives.update(e.path for e in os.scandir(root)
                          if e.is_dir() and os.path.ismount(e.path))
    return sorted(drives)


def drive_flash(drive, source, extra, log, progress):
    """Copies update.bin (and optionally update.all) to the device's drive."""
    if not os.path.ismount(drive):
        raise ToolError(f"{drive} is not a mounted drive.")
    files = [(source, "update.bin")]
    if extra:
        files.append((extra, "update.all"))
    for i, (src, name) in enumerate(files):
        log(f"Copying: {name}")
        with open(src, "rb") as fin, open(os.path.join(drive, name), "wb") as fout:
            shutil.copyfileobj(fin, fout)
            fout.flush()
            os.fsync(fout.fileno())
        progress((i + 1) * 100 // len(files))
    log("Copy done. Wait 15 seconds, then power cycle the device.")
