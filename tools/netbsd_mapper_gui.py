#!/usr/bin/env python3
"""Small Tkinter front end for netbsd_mapper.py."""

from __future__ import annotations

import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


ROOT = Path(__file__).resolve().parent.parent
ANALYZER = ROOT / "tools" / "netbsd_mapper.py"
CHECKLIST = ROOT / "docs" / "netbsd-mapping-checklist.md"


class MapperWindow:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("ZTE Speedport — NetBSD Mapper")
        self.root.geometry("980x720")
        self.root.minsize(760, 520)

        self.capture_path: Path | None = None
        self.busy = False
        self.status = tk.StringVar(value="Έτοιμο — η ανάλυση είναι μόνο για ανάγνωση.")
        self.capture_label = tk.StringVar(value="Δεν έχει επιλεγεί capture")
        self.json_mode = tk.BooleanVar(value=False)

        self._build_ui()

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=12)
        outer.pack(fill="both", expand=True)

        title = ttk.Label(outer, text="Χαρτογράφηση NetBSD για ZTE Speedport Entry 2i", font=("TkDefaultFont", 16, "bold"))
        title.pack(anchor="w", pady=(0, 4))
        subtitle = ttk.Label(outer, text="Έλεγχος διαθέσιμων στοιχείων, κενών και ασφαλών επόμενων βημάτων.")
        subtitle.pack(anchor="w", pady=(0, 12))

        controls = ttk.Frame(outer)
        controls.pack(fill="x", pady=(0, 8))

        self.scan_button = ttk.Button(controls, text="Σάρωση φακέλου", command=self.scan_project)
        self.scan_button.pack(side="left", padx=(0, 6))
        self.choose_button = ttk.Button(controls, text="Επιλογή capture…", command=self.choose_capture)
        self.choose_button.pack(side="left", padx=6)
        self.capture_button = ttk.Button(controls, text="Ανάλυση capture", command=self.scan_capture)
        self.capture_button.pack(side="left", padx=6)
        self.checklist_button = ttk.Button(controls, text="Άνοιγμα checklist", command=self.open_checklist)
        self.checklist_button.pack(side="left", padx=6)
        self.clear_button = ttk.Button(controls, text="Καθαρισμός", command=self.clear_output)
        self.clear_button.pack(side="right", padx=(6, 0))

        options = ttk.Frame(outer)
        options.pack(fill="x", pady=(0, 8))
        ttk.Label(options, textvariable=self.capture_label).pack(side="left", fill="x", expand=True)
        ttk.Checkbutton(options, text="JSON", variable=self.json_mode).pack(side="right")

        output_frame = ttk.Frame(outer)
        output_frame.pack(fill="both", expand=True)
        self.output = tk.Text(output_frame, wrap="word", font=("Menlo", 11), undo=False)
        scrollbar = ttk.Scrollbar(output_frame, orient="vertical", command=self.output.yview)
        self.output.configure(yscrollcommand=scrollbar.set)
        self.output.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.output.insert("1.0", "Πάτησε «Σάρωση φακέλου» για σύνοψη.\n\nΓια νέο output από το router, επίλεξε πρώτα το αρχείο capture και μετά πάτησε «Ανάλυση capture».\n")
        self.output.configure(state="disabled")

        footer = ttk.Frame(outer)
        footer.pack(fill="x", pady=(8, 0))
        self.progress = ttk.Progressbar(footer, mode="indeterminate", length=140)
        self.progress.pack(side="right")
        ttk.Label(footer, textvariable=self.status).pack(side="left", fill="x", expand=True)

    def _set_output(self, value: str) -> None:
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", value)
        self.output.configure(state="disabled")
        self.output.yview_moveto(0)

    def _set_busy(self, value: bool) -> None:
        self.busy = value
        state = "disabled" if value else "normal"
        for button in (self.scan_button, self.choose_button, self.capture_button, self.checklist_button, self.clear_button):
            button.configure(state=state)
        if value:
            self.progress.start(12)
            self.status.set("Ανάλυση σε εξέλιξη…")
        else:
            self.progress.stop()

    def _run_analyzer(self, capture: Path | None) -> None:
        if self.busy:
            return
        command = [sys.executable, str(ANALYZER)]
        if capture is not None:
            command.extend(["--capture", str(capture)])
        if self.json_mode.get():
            command.append("--json")

        self._set_busy(True)

        def worker() -> None:
            try:
                result = subprocess.run(
                    command,
                    cwd=str(ROOT),
                    capture_output=True,
                    text=True,
                    timeout=180,
                    check=False,
                )
                if result.returncode == 0:
                    output = result.stdout
                    message = "Η ανάλυση ολοκληρώθηκε."
                else:
                    output = result.stderr or result.stdout or "Άγνωστο σφάλμα ανάλυσης."
                    message = "Η ανάλυση επέστρεψε σφάλμα."
            except subprocess.TimeoutExpired:
                output = "Η ανάλυση ξεπέρασε το όριο των 180 δευτερολέπτων."
                message = "Η ανάλυση σταμάτησε λόγω timeout."
            except OSError as error:
                output = "Δεν ήταν δυνατή η εκκίνηση του analyzer: {0}".format(error)
                message = "Αποτυχία εκκίνησης."
            self.root.after(0, lambda: self._finish_run(output, message))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_run(self, output: str, message: str) -> None:
        self._set_output(output)
        self._set_busy(False)
        self.status.set(message)

    def scan_project(self) -> None:
        self._run_analyzer(None)

    def choose_capture(self) -> None:
        selected = filedialog.askopenfilename(
            title="Επίλεξε κείμενο από το router",
            initialdir=str(ROOT),
            filetypes=[("Text captures", "*.txt *.log *.out"), ("Όλα τα αρχεία", "*" )],
        )
        if selected:
            self.capture_path = Path(selected)
            self.capture_label.set("Capture: " + self.capture_path.name)
            self.status.set("Επιλέχθηκε capture. Πάτησε «Ανάλυση capture».")

    def scan_capture(self) -> None:
        if self.capture_path is None:
            messagebox.showinfo("Δεν επιλέχθηκε capture", "Πάτησε πρώτα «Επιλογή capture…».")
            return
        self._run_analyzer(self.capture_path)

    def open_checklist(self) -> None:
        if not CHECKLIST.is_file():
            messagebox.showerror("Δεν βρέθηκε αρχείο", "Δεν βρέθηκε το docs/netbsd-mapping-checklist.md.")
            return
        webbrowser.open(CHECKLIST.as_uri())

    def clear_output(self) -> None:
        self._set_output("")
        self.status.set("Η προβολή καθαρίστηκε.")


def main() -> int:
    root = tk.Tk()
    MapperWindow(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
