from __future__ import annotations

import tkinter as tk
from tkinter import ttk, messagebox


class SettingsWindow:
    def __init__(self, root, initial_config: dict, on_save):
        self.root = root
        self.on_save = on_save
        self.window = tk.Toplevel(root)
        self.window.title("NoiseGuard Settings")
        self.window.geometry("420x460")
        self.window.resizable(False, False)

        self.entries = {}

        fields = [
            ("threshold_db", "Threshold dBFS"),
            ("user_offset_db", "User Offset dB"),
            ("block_seconds", "Block Seconds"),
            ("debounce_seconds", "Debounce Seconds"),
            ("cooldown_seconds", "Cooldown Seconds"),
            ("internal_mic_name_regex", "Mic Name Regex"),
        ]

        row = 0
        for key, label in fields:
            ttk.Label(self.window, text=label).grid(row=row, column=0, sticky="w", padx=10, pady=6)
            entry = ttk.Entry(self.window, width=40)
            entry.insert(0, str(initial_config.get(key, "")))
            entry.grid(row=row, column=1, padx=10, pady=6)
            self.entries[key] = entry
            row += 1

        self.allow_lan_var = tk.BooleanVar(value=bool(initial_config.get("allow_lan", False)))
        ttk.Checkbutton(self.window, text="Enable LAN control (restart service)", variable=self.allow_lan_var).grid(
            row=row, column=0, columnspan=2, sticky="w", padx=10, pady=6
        )
        row += 1

        ttk.Button(self.window, text="Save", command=self._save).grid(row=row, column=0, padx=10, pady=12)
        ttk.Button(self.window, text="Cancel", command=self.window.destroy).grid(row=row, column=1, padx=10, pady=12)

    def _save(self):
        try:
            payload = {
                "threshold_db": float(self.entries["threshold_db"].get()),
                "user_offset_db": float(self.entries["user_offset_db"].get()),
                "block_seconds": int(float(self.entries["block_seconds"].get())),
                "debounce_seconds": float(self.entries["debounce_seconds"].get()),
                "cooldown_seconds": float(self.entries["cooldown_seconds"].get()),
                "internal_mic_name_regex": self.entries["internal_mic_name_regex"].get(),
                "allow_lan": bool(self.allow_lan_var.get()),
            }
            if payload["block_seconds"] < 4:
                messagebox.showerror("Invalid", "Block seconds must be >= 4.")
                return
        except ValueError:
            messagebox.showerror("Invalid", "Please check numeric fields.")
            return
        if self.on_save(payload):
            self.window.destroy()
        else:
            messagebox.showerror("Failed", "Could not save settings. Check token or service status.")
