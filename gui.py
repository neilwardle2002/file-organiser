#!/usr/bin/env python3
"""
File Organiser — simple desktop GUI (Tkinter).

A windowed front end for organiser.py. It does NOT duplicate the
organise / duplicates / search / tag / report logic: every button
calls the same functions in organiser.py, with their output
captured and shown in the results area.

Safety — same rules as the command-line tool:
  * Preview / dry-run is the default. Nothing is moved until you
    press Apply, and Apply asks for confirmation first.
  * Files are never deleted. Extra duplicate copies are moved to
    a _duplicates/ folder.
  * The Apply button is only enabled after an Organise or
    Duplicates preview, and only applies that previewed action.

Run:
  python3 gui.py

Requires Python 3.9 or later. Tkinter comes with Python, so
there are no extra dependencies. Pillow is optional, exactly
as in organiser.py.
"""

from __future__ import annotations

import contextlib
import io
import os
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext

# Make sure organiser.py (in the same folder as this file) can be
# imported whether the GUI is run from this folder or elsewhere.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import organiser  # noqa: E402  (import after sys.path setup)


# ---------------------------------------------------------------------------
# Logic shared by the GUI and the headless tests
# ---------------------------------------------------------------------------

def run_cli(argv: list[str]) -> tuple[int, str]:
    """Run one organiser.py command and return (exit_code, output).

    This is what every GUI button uses: it parses the same arguments
    the command line would, calls the same command function, and
    captures everything it prints, so the GUI shows exactly what
    the CLI would show. No Tkinter is involved, so it can be
    tested without a display.
    """
    parser = organiser.build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        # argparse calls sys.exit() on bad arguments / --help.
        return int(exc.code or 0), ""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        code = args.func(args)
    return code, buf.getvalue()


def preview_organise(folder: str, mode: str = "all") -> tuple[int, str]:
    """Dry-run preview of organising a folder."""
    return run_cli(["organise", folder, "--mode", mode])


def apply_organise(folder: str, mode: str = "all") -> tuple[int, str]:
    """Actually move files, exactly as previewed (re-plans first)."""
    return run_cli(["organise", folder, "--mode", mode, "--apply"])


def preview_duplicates(folder: str) -> tuple[int, str]:
    """Dry-run preview of duplicate detection in a folder."""
    return run_cli(["duplicates", folder])


def apply_duplicates(folder: str) -> tuple[int, str]:
    """Move extra duplicate copies to _duplicates/."""
    return run_cli(["duplicates", folder, "--apply"])


def search_files(folder: str, name: str = "", ext: str = "") -> tuple[int, str]:
    """Search a folder by filename substring and/or extension."""
    argv = ["search", folder]
    if name:
        argv += ["--name", name]
    if ext:
        argv += ["--ext", ext]
    return run_cli(argv)


def report_folder(folder: str) -> tuple[int, str]:
    """Summary report for a folder."""
    return run_cli(["report", folder])


def tag_file(folder: str, file: str, tags: list[str]) -> tuple[int, str]:
    """Add tag(s) to a file. Tags are stored in the folder's
    .organiser-tags.json, so they travel with that folder."""
    store = str(Path(folder) / organiser.DEFAULT_TAGS_FILE)
    argv = ["tag", "--tags-file", store, "add", file] + tags
    return run_cli(argv)


def find_tag(folder: str, tag: str) -> tuple[int, str]:
    """Find files in a folder's tags store that have a given tag."""
    store = str(Path(folder) / organiser.DEFAULT_TAGS_FILE)
    return run_cli(["tag", "--tags-file", store, "find", tag])


def validate_folder(folder: str) -> str | None:
    """Return an error message if folder is not a usable directory."""
    if not folder.strip():
        return "Choose a folder first (Browse)."
    if not Path(folder).is_dir():
        return f"{folder} is not a folder."
    return None


# ---------------------------------------------------------------------------
# GUI
# ---------------------------------------------------------------------------

class OrganiserApp:
    """Tkinter window. All work goes through run_cli() above."""

    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("File Organiser")
        root.geometry("780x620")
        # The pending action Apply would carry out, or None.
        # Only set after an Organise/Duplicates preview.
        self.pending_action: str | None = None
        self.pending_folder: str = ""
        self.pending_mode: str = "all"

        # -- Folder row ------------------------------------------------
        folder_frame = tk.Frame(root)
        folder_frame.pack(fill="x", padx=10, pady=(10, 5))
        tk.Label(folder_frame, text="Folder:").pack(side="left")
        self.folder_var = tk.StringVar()
        self.folder_entry = tk.Entry(folder_frame, textvariable=self.folder_var)
        self.folder_entry.pack(side="left", fill="x", expand=True, padx=5)
        tk.Button(folder_frame, text="Browse…",
                  command=self.browse_folder).pack(side="left")

        # -- Search row -------------------------------------------------
        search_frame = tk.LabelFrame(root, text="Search")
        search_frame.pack(fill="x", padx=10, pady=5)
        tk.Label(search_frame, text="Name contains:").grid(
            row=0, column=0, sticky="w", padx=5, pady=5)
        self.search_var = tk.StringVar()
        tk.Entry(search_frame, textvariable=self.search_var, width=28).grid(
            row=0, column=1, padx=5, pady=5)
        tk.Label(search_frame, text="Extension:").grid(
            row=0, column=2, sticky="w", padx=5, pady=5)
        self.ext_var = tk.StringVar()
        tk.Entry(search_frame, textvariable=self.ext_var, width=10).grid(
            row=0, column=3, padx=5, pady=5)
        tk.Button(search_frame, text="Search",
                  command=self.on_search).grid(row=0, column=4, padx=5, pady=5)

        # -- Tag row ----------------------------------------------------
        tag_frame = tk.LabelFrame(root, text="Tag a file")
        tag_frame.pack(fill="x", padx=10, pady=5)
        tk.Label(tag_frame, text="File:").grid(
            row=0, column=0, sticky="w", padx=5, pady=5)
        self.tag_file_var = tk.StringVar()
        tk.Entry(tag_frame, textvariable=self.tag_file_var, width=38).grid(
            row=0, column=1, padx=5, pady=5)
        tk.Button(tag_frame, text="Browse file…",
                  command=self.browse_tag_file).grid(row=0, column=2, padx=5, pady=5)
        tk.Label(tag_frame, text="Tag(s):").grid(
            row=1, column=0, sticky="w", padx=5, pady=5)
        self.tag_var = tk.StringVar()
        tk.Entry(tag_frame, textvariable=self.tag_var, width=28).grid(
            row=1, column=1, sticky="w", padx=5, pady=5)
        tk.Button(tag_frame, text="Add tag",
                  command=self.on_add_tag).grid(row=1, column=2, padx=5, pady=5)
        tk.Button(tag_frame, text="Find tag",
                  command=self.on_find_tag).grid(row=1, column=3, padx=5, pady=5)

        # -- Action buttons ---------------------------------------------
        action_frame = tk.Frame(root)
        action_frame.pack(fill="x", padx=10, pady=5)
        tk.Button(action_frame, text="Organise (preview)",
                  command=self.on_organise_preview).pack(side="left", padx=2)
        tk.Button(action_frame, text="Duplicates",
                  command=self.on_duplicates_preview).pack(side="left", padx=2)
        tk.Button(action_frame, text="Report",
                  command=self.on_report).pack(side="left", padx=2)
        self.apply_button = tk.Button(
            action_frame, text="Apply", state="disabled",
            command=self.on_apply)
        self.apply_button.pack(side="right", padx=2)
        tk.Button(action_frame, text="Clear",
                  command=self.clear_results).pack(side="right", padx=2)

        # -- Results area -----------------------------------------------
        tk.Label(root, text="Preview / results:").pack(
            anchor="w", padx=10, pady=(5, 0))
        self.results = scrolledtext.ScrolledText(
            root, wrap="word", height=18, state="disabled")
        self.results.pack(fill="both", expand=True, padx=10, pady=5)

        # -- Status bar ---------------------------------------------------
        self.status_var = tk.StringVar(value="Ready — preview first, nothing moves until you press Apply.")
        tk.Label(root, textvariable=self.status_var, anchor="w",
                 relief="sunken").pack(fill="x", padx=10, pady=(0, 10))

    # -- helpers ---------------------------------------------------------
    def show(self, text: str, status: str = "") -> None:
        self.results.config(state="normal")
        self.results.insert("end", text)
        if not text.endswith("\n"):
            self.results.insert("end", "\n")
        self.results.see("end")
        self.results.config(state="disabled")
        if status:
            self.status_var.set(status)

    def clear_results(self) -> None:
        self.results.config(state="normal")
        self.results.delete("1.0", "end")
        self.results.config(state="disabled")
        self.set_pending(None, "")
        self.status_var.set("Cleared.")

    def set_pending(self, action: str | None, folder: str) -> None:
        """Arm or disarm the Apply button for one previewed action."""
        self.pending_action = action
        self.pending_folder = folder
        self.apply_button.config(
            state="normal" if action else "disabled")

    def browse_folder(self) -> None:
        chosen = filedialog.askdirectory(title="Choose a folder to organise")
        if chosen:
            self.folder_var.set(chosen)
            self.set_pending(None, "")
            self.status_var.set(f"Folder: {chosen}")

    def browse_tag_file(self) -> None:
        folder = self.folder_var.get().strip()
        chosen = filedialog.askopenfilename(
            title="Choose a file to tag",
            initialdir=folder if Path(folder).is_dir() else None)
        if chosen:
            self.tag_file_var.set(chosen)

    def need_folder(self) -> str | None:
        folder = self.folder_var.get().strip()
        err = validate_folder(folder)
        if err:
            messagebox.showwarning("File Organiser", err)
            self.status_var.set(err)
            return None
        return folder

    # -- button handlers ---------------------------------------------------
    def on_organise_preview(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        _code, out = preview_organise(folder)
        self.show(out, "Organise preview — nothing moved. Press Apply to move these files.")
        self.set_pending("organise", folder)

    def on_duplicates_preview(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        _code, out = preview_duplicates(folder)
        self.show(out, "Duplicates preview — nothing moved. Press Apply to move extra copies to _duplicates/.")
        self.set_pending("duplicates", folder)

    def on_search(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        _code, out = search_files(
            folder, self.search_var.get().strip(),
            self.ext_var.get().strip())
        self.show(out, "Search done.")
        self.set_pending(None, "")

    def on_report(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        _code, out = report_folder(folder)
        self.show(out, "Report done.")
        self.set_pending(None, "")

    def on_add_tag(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        file = self.tag_file_var.get().strip()
        tags = self.tag_var.get().split()
        if not file:
            messagebox.showwarning("File Organiser", "Choose a file to tag first.")
            return
        if not tags:
            messagebox.showwarning("File Organiser", "Type one or more tags first.")
            return
        if not Path(file).is_file():
            messagebox.showwarning("File Organiser", f"{file} is not a file.")
            return
        _code, out = tag_file(folder, file, tags)
        self.show(out, "Tag added.")
        self.set_pending(None, "")

    def on_find_tag(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        tag = self.tag_var.get().strip().split()[0] if self.tag_var.get().strip() else ""
        if not tag:
            messagebox.showwarning("File Organiser", "Type a tag to find first.")
            return
        _code, out = find_tag(folder, tag)
        self.show(out, f"Tag search done: {tag}")
        self.set_pending(None, "")

    def on_apply(self) -> None:
        if not self.pending_action:
            return
        action = self.pending_action
        folder = self.pending_folder
        if action == "organise":
            question = ("Move the files shown in the Organise preview?\n\n"
                        "Photos go to Photos/YYYY/MM/ and other files to "
                        "their type folders. Nothing is deleted.")
        else:  # duplicates
            question = ("Move the extra duplicate copies shown in the "
                        "preview to _duplicates/?\n\nThe earliest copy of "
                        "each group is kept. Nothing is deleted.")
        if not messagebox.askyesno("Apply — are you sure?", question):
            self.status_var.set("Apply cancelled — nothing moved.")
            return
        if action == "organise":
            _code, out = apply_organise(folder)
        else:
            _code, out = apply_duplicates(folder)
        self.show(out, "Applied.")
        # The preview has now been used up; a new preview is needed
        # before Apply can run again.
        self.set_pending(None, "")


def main() -> int:
    root = tk.Tk()
    OrganiserApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
