#!/usr/bin/env python3
"""Simple NanoVNA firmware backup and flashing window."""

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

import devices

NO_BACKUP_SERIAL = ("Backup is not possible: the bootloader can only write the flash. "
                    "Keep the vendor's firmware file.")

# name: (kind, link address, instructions, why there is no backup)
MODELS = {
    "NanoVNA-H / H4": (
        "dfu", None,
        "DFU mode: with the device off, hold the jog switch pushed in (or short "
        "the BOOT0 jumper), then power on. With running firmware the "
        "\"Enter DFU mode\" button works too.",
        None),
    "NanoVNA V2 / V2 Plus": (
        "serial", 0x08004000,
        "Bootloader mode: hold the left button while powering on (white screen).",
        NO_BACKUP_SERIAL),
    "NanoVNA V2 Plus4 / Plus4 Pro": (
        "serial", 0x08008000,
        "Bootloader mode: hold the left button while powering on (white screen).",
        NO_BACKUP_SERIAL),
    "LiteVNA 62 / 64": (
        "serial", 0x08004000,
        "Bootloader mode: hold the jog switch pushed in while powering on (black "
        "screen).",
        NO_BACKUP_SERIAL),
    "NanoVNA-F / F V2": (
        "drive", None,
        "Update mode: with USB connected, hold the middle button while powering "
        "on. A USB drive appears, mount it.",
        "Backup is not possible: the firmware cannot be read through the update "
        "drive. Keep the vendor's firmware file."),
}


class App:
    def __init__(self, root):
        self.root = root
        self.queue = queue.Queue()
        self.busy = False
        root.title("NanoVNA firmware tool")
        root.minsize(640, 480)
        root.protocol("WM_DELETE_WINDOW", self.close)

        frame = ttk.Frame(root, padding=12)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)

        self.model = tk.StringVar(value=next(iter(MODELS)))
        self.target = tk.StringVar()
        self.firmware = tk.StringVar()
        self.extra = tk.StringVar()

        ttk.Label(frame, text="Model").grid(row=0, column=0, sticky="w")
        combo = ttk.Combobox(frame, textvariable=self.model, values=list(MODELS),
                             state="readonly")
        combo.grid(row=0, column=1, columnspan=2, sticky="ew", pady=2)
        combo.bind("<<ComboboxSelected>>", lambda _: self.model_changed())

        self.help = ttk.Label(frame, wraplength=600, justify="left")
        self.help.grid(row=1, column=0, columnspan=3, sticky="w", pady=8)

        self.target_label = ttk.Label(frame)
        self.target_label.grid(row=2, column=0, sticky="w")
        self.target_box = ttk.Combobox(frame, textvariable=self.target)
        self.target_box.grid(row=2, column=1, sticky="ew", pady=2)
        self.refresh_button = ttk.Button(frame, text="Refresh", command=self.refresh)
        self.refresh_button.grid(row=2, column=2, sticky="ew", padx=(6, 0))

        ttk.Label(frame, text="Firmware").grid(row=3, column=0, sticky="w")
        ttk.Entry(frame, textvariable=self.firmware).grid(row=3, column=1,
                                                          sticky="ew", pady=2)
        browse = ttk.Button(frame, text="Browse",
                            command=lambda: self.browse(self.firmware))
        browse.grid(row=3, column=2, sticky="ew", padx=(6, 0))

        self.extra_widgets = [
            ttk.Label(frame, text="update.all"),
            ttk.Entry(frame, textvariable=self.extra),
            ttk.Button(frame, text="Browse",
                       command=lambda: self.browse(self.extra)),
        ]
        for column, widget in enumerate(self.extra_widgets):
            widget.grid(row=4, column=column, sticky="ew" if column else "w",
                        padx=(6, 0) if column == 2 else 0, pady=2)

        buttons = ttk.Frame(frame)
        buttons.grid(row=5, column=0, columnspan=3, sticky="w", pady=8)
        self.check_button = ttk.Button(buttons, text="Check connection",
                                       command=self.check)
        self.dfu_button = ttk.Button(buttons, text="Enter DFU mode",
                                     command=self.enter_dfu)
        self.backup_button = ttk.Button(buttons, text="Back up...", command=self.backup)
        self.flash_button = ttk.Button(buttons, text="Flash", command=self.flash)
        for button in (self.check_button, self.dfu_button, self.backup_button,
                       self.flash_button):
            button.pack(side="left", padx=(0, 6))

        self.note = ttk.Label(frame, wraplength=600, foreground="#a05000")
        self.note.grid(row=6, column=0, columnspan=3, sticky="w")

        self.bar = ttk.Progressbar(frame, maximum=100)
        self.bar.grid(row=7, column=0, columnspan=3, sticky="ew", pady=6)
        self.log_box = tk.Text(frame, height=10, state="disabled", wrap="word")
        self.log_box.grid(row=8, column=0, columnspan=3, sticky="nsew")
        frame.rowconfigure(8, weight=1)

        self.model_changed()
        self.poll()

    # --- interface -------------------------------------------------------------

    @property
    def kind(self):
        return MODELS[self.model.get()][0]

    def model_changed(self):
        kind, _, help_text, no_backup = MODELS[self.model.get()]
        self.help.config(text=help_text)
        self.note.config(text=no_backup or "")
        self.target_label.config(text={"dfu": "Serial port", "serial": "Serial port",
                                       "drive": "Drive"}[kind])
        for widget in self.extra_widgets:
            widget.grid() if kind == "drive" else widget.grid_remove()
        self.firmware.set("")
        self.extra.set("")
        self.refresh()
        self.update_buttons()

    def update_buttons(self):
        def state(enabled):
            return "normal" if enabled and not self.busy else "disabled"
        self.check_button.config(state=state(self.kind != "drive"))
        self.dfu_button.config(state=state(self.kind == "dfu"))
        self.backup_button.config(state=state(self.kind == "dfu"))
        self.flash_button.config(state=state(True))
        self.refresh_button.config(state=state(True))

    def refresh(self):
        found = (devices.mounted_drives() if self.kind == "drive"
                 else devices.serial_ports())
        self.target_box.config(values=found)
        self.target.set(found[0] if found else "")

    def browse(self, variable):
        types = [("Firmware", "*.bin *.dfu *.all"), ("All files", "*")]
        name = filedialog.askopenfilename(filetypes=types)
        if name:
            variable.set(name)

    def log(self, text):
        self.log_box.config(state="normal")
        self.log_box.insert("end", text + "\n")
        self.log_box.see("end")
        self.log_box.config(state="disabled")

    def close(self):
        if self.busy:
            messagebox.showwarning("Operation in progress",
                                   "Wait until the operation finishes.")
            return
        self.root.destroy()

    # --- background thread ----------------------------------------------------------

    def run(self, work, done=None):
        """Runs work(log, progress) in the background, done(result) on the GUI."""
        self.busy = True
        self.update_buttons()
        self.bar["value"] = 0

        def target():
            try:
                result = work(lambda t: self.queue.put(("log", t)),
                              lambda p: self.queue.put(("progress", p)))
                self.queue.put(("done", (done, result)))
            except Exception as error:
                self.queue.put(("error", str(error)))

        threading.Thread(target=target, daemon=True).start()

    def poll(self):
        while not self.queue.empty():
            event, value = self.queue.get()
            if event == "log":
                self.log(value)
            elif event == "progress":
                self.bar["value"] = value
            else:
                self.busy = False
                self.update_buttons()
                if event == "error":
                    self.log("ERROR: " + value)
                    messagebox.showerror("Error", value)
                elif value[0]:
                    value[0](value[1])
        self.root.after(100, self.poll)

    # --- actions -----------------------------------------------------------

    def need_target(self):
        if self.target.get():
            return self.target.get()
        messagebox.showerror("Error", f"Nothing selected: {self.target_label['text']}.")
        return None

    def check(self):
        if self.kind == "dfu":
            self.run(lambda log, _: devices.dfu_probe(log))
        elif port := self.need_target():
            self.run(lambda log, _: devices.serial_probe(port, log))

    def enter_dfu(self):
        if port := self.need_target():
            self.run(lambda log, _: devices.h_enter_dfu(port, log))

    def backup(self):
        name = filedialog.asksaveasfilename(
            initialfile=f"nanovna-h-backup-{datetime.now():%Y%m%d-%H%M%S}.bin",
            defaultextension=".bin", filetypes=[("Firmware backup", "*.bin")])
        if name:
            self.run(lambda log, progress: devices.dfu_backup(name, log, progress))

    def confirm(self, warnings):
        text = "\n\n".join(warnings + [
            f"Model: {self.model.get()}\nFile: {os.path.basename(self.firmware.get())}",
            "Flash it? Do not unplug the device meanwhile."])
        return messagebox.askokcancel("Flash", text,
                                      icon="warning" if warnings else "question")

    def flash(self):
        source = self.firmware.get()
        if not os.path.isfile(source):
            messagebox.showerror("Error", "Choose a firmware file.")
            return
        kind, base = MODELS[self.model.get()][:2]
        if kind == "dfu":
            self.flash_dfu(source)
            return
        target = self.need_target()
        if not target:
            return
        if kind == "serial":
            try:
                image, warnings = devices.serial_prepare(source, base)
            except (devices.ToolError, OSError) as error:
                messagebox.showerror("Error", str(error))
                return
            if self.confirm(warnings):
                self.run(lambda log, progress: devices.serial_flash(
                    target, image, log, progress))
        else:
            extra = self.extra.get()
            warnings = ["The file contents cannot be checked for this model. Only use "
                        "the vendor's firmware for this exact type."]
            if self.confirm(warnings):
                self.run(lambda log, progress: devices.drive_flash(
                    target, source, extra, log, progress))

    def flash_dfu(self, source):
        # Identify the device first: checking the file depends on the flash size.
        def prepare(log, _):
            path, size = devices.dfu_probe(log)
            return (path, *devices.dfu_prepare(source, size))

        def ask(result):
            path, args, warnings = result
            if self.confirm(warnings):
                self.run(lambda log, progress: devices.dfu_flash(
                    path, args, log, progress))

        self.run(prepare, ask)


def selftest():
    """Used by the release build: can the window be built and dfu-util run?"""
    try:
        root = tk.Tk()
        App(root)
        root.update()
        root.destroy()
        exe = devices.find_dfu_util()
        here = os.path.dirname(os.path.abspath(devices.__file__))
        if getattr(sys, "frozen", False) and not os.path.samefile(
                os.path.dirname(exe), here):
            raise devices.ToolError(f"Not using the bundled dfu-util: {exe}")
        subprocess.run([exe, "-V"], check=True, capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as error:
        print(f"selftest failed: {error}", file=sys.stderr)
        return 1
    print("selftest OK")
    return 0


def main():
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
