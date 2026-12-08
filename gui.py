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
  * Files are never deleted — except by Purge, which only ever
    deletes files inside _similar/ and _duplicates/ older than
    the days you set, only after a preview and a confirmation.
    Extra duplicate copies are moved to a _duplicates/ folder.
  * The Apply button is only enabled after an Organise or
    Duplicates preview, and only applies that previewed action.
    (The same rule covers the Sort, Similar, Empty folders,
    Rename, Undo, Takeout and Purge previews.)
  * "What's changed" reports new / moved / deleted files since
    the last snapshot (first press creates the snapshot).
    "Schedule" shows the current weekly preview schedule and
    creates a ready-made script for it — preview/report only,
    nothing is installed until you run the command shown.
  * "Health check" is read-only: disk space per drive, biggest
    folders, uptime, and the Windows checks to run yourself
    (CrystalDiskInfo for SMART, sfc, DISM, Memory Diagnostic).
    "Broken shortcuts" previews .lnk / .url shortcuts whose
    target is gone; Apply moves only the broken ones to
    _broken-shortcuts/.

Run:
  python3 gui.py

Requires Python 3.9 or later. Tkinter comes with Python, so
there are no extra dependencies. Pillow is optional, exactly
as in organiser.py.
"""

from __future__ import annotations

import contextlib
import io
import json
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


def export_report(folder: str, out: str) -> tuple[int, str]:
    """Export the folder report as JSON to `out`."""
    return run_cli(["report", folder, "--export", out])


def similar_files(folder: str) -> tuple[int, str]:
    """Preview similar / dark / blank photos in a folder."""
    return run_cli(["similar", folder])


def apply_similar(folder: str) -> tuple[int, str]:
    """Move flagged similar files to _similar/ (never delete)."""
    return run_cli(["similar", folder, "--apply"])


def empty_folders(folder: str) -> tuple[int, str]:
    """List empty folders in a folder."""
    return run_cli(["empty", folder])


def apply_empty_folders(folder: str) -> tuple[int, str]:
    """Remove verified-empty folders (explicit, previewed first)."""
    return run_cli(["empty", folder, "--apply", "--remove-empty"])


def large_files(folder: str) -> tuple[int, str]:
    """List large files and old installers in a folder."""
    return run_cli(["large", folder, "--installers"])


def preview_sort(folder: str) -> tuple[int, str]:
    """Dry-run preview of sorting a Downloads-style folder."""
    return run_cli(["sort", folder])


def apply_sort(folder: str) -> tuple[int, str]:
    """Actually sort a Downloads-style folder into categories."""
    return run_cli(["sort", folder, "--apply"])


def preview_rename(folder: str) -> tuple[int, str]:
    """Dry-run preview of bulk renaming (strip ' (1)' copies)."""
    return run_cli(["rename", folder, "--strip-copies"])


def apply_rename(folder: str) -> tuple[int, str]:
    """Actually rename files, stripping ' (1)' copies."""
    return run_cli(["rename", folder, "--strip-copies", "--apply"])


def content_search(folder: str, text: str) -> tuple[int, str]:
    """Find files containing `text`."""
    return run_cli(["content", folder, "--text", text])


def undo_moves(folder: str) -> tuple[int, str]:
    """Preview undoing the folder's logged moves."""
    return run_cli(["undo", folder])


def apply_undo(folder: str) -> tuple[int, str]:
    """Actually undo the folder's logged moves."""
    return run_cli(["undo", folder, "--apply"])


def compare_pairs(folder: str, source: str = "both") -> list:
    """Comparable image groups in a folder (structured, not text).

    Returns organiser.find_compare_pairs() output: a list of
    {"kind", "reason", "members": [Path, ...]}. Headless-safe —
    no window or display is needed; thumbnails are only made
    inside the Compare window itself, when it is opened.
    """
    return organiser.find_compare_pairs(Path(folder).resolve(), source)


def compare_details(path: str) -> dict:
    """Name / size / date / dimensions for one image (headless-safe)."""
    return organiser.image_details(Path(path))


def compare_keep(folder: str, keep: str, other: str,
                 holding: str = "_similar") -> tuple[int, str]:
    """Keep one file, move the other to _similar/_duplicates/."""
    return run_cli(["compare", folder, "--keep", keep, "--move", other,
                    "--holding", holding, "--apply"])


def preview_takeout(folder: str, mode: str = "all") -> tuple[int, str]:
    """Dry-run preview of sorting a Google Photos Takeout export."""
    return run_cli(["takeout", folder, "--mode", mode])


def apply_takeout(folder: str, mode: str = "all") -> tuple[int, str]:
    """Actually sort a Takeout export (re-plans first)."""
    return run_cli(["takeout", folder, "--mode", mode, "--apply"])


def preview_changes(folder: str) -> tuple[int, str]:
    """Report what changed since the folder's last snapshot.

    First run creates the snapshot (.organiser-snapshot.json in
    the folder) instead of reporting changes.
    """
    return run_cli(["changes", folder])


def schedule_list() -> tuple[int, str]:
    """Show the current weekly preview schedule, if any."""
    return run_cli(["schedule", "--list"])


def create_schedule(folder: str) -> tuple[int, str]:
    """Generate the weekly preview script for a folder.

    Script-only: it writes the .bat / .sh and prints the
    schtasks / cron command, but does not install anything —
    the user runs the command shown (or the script) themselves.
    """
    return run_cli(["schedule", "--add", "--folder", folder,
                    "--script-only"])


def health_folder(folder: str) -> tuple[int, str]:
    """Read-only health check for a folder (and its drives)."""
    return run_cli(["health", folder])


def export_health(folder: str, out: str) -> tuple[int, str]:
    """Export the health check as JSON to `out`."""
    return run_cli(["health", folder, "--export", out])


def preview_shortcuts(folder: str) -> tuple[int, str]:
    """Dry-run preview of broken shortcuts in a folder."""
    return run_cli(["shortcuts", folder])


def apply_shortcuts(folder: str) -> tuple[int, str]:
    """Move broken shortcuts to _broken-shortcuts/ (never delete)."""
    return run_cli(["shortcuts", folder, "--apply"])


def preview_purge(folder: str, days: int = 30) -> tuple[int, str]:
    """Dry-run preview of purging old quarantined files."""
    return run_cli(["purge", folder, "--days", str(days)])


def apply_purge(folder: str, days: int = 30) -> tuple[int, str]:
    """Permanently delete quarantined files older than `days`.

    Only ever called after the GUI has shown the preview and
    asked for confirmation — this is the tool's only deletion.
    """
    return run_cli(["purge", folder, "--days", str(days), "--apply"])


GUI_CONFIG_FILE = Path.home() / ".file-organiser.json"


def load_last_folder() -> str:
    """The last folder used in the GUI, remembered between runs."""
    try:
        data = json.loads(GUI_CONFIG_FILE.read_text(encoding="utf-8"))
        folder = data.get("last_folder", "")
        return folder if isinstance(folder, str) else ""
    except (OSError, ValueError):
        return ""


def save_last_folder(folder: str) -> None:
    try:
        GUI_CONFIG_FILE.write_text(
            json.dumps({"last_folder": folder}, indent=2),
            encoding="utf-8")
    except OSError:
        pass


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
# Side-by-side comparison window
# ---------------------------------------------------------------------------

def make_thumbnail(path: str, max_px: int = 320):
    """A Tk PhotoImage thumbnail for `path`, or None.

    Returns None (never raises) when Pillow is missing, the file
    cannot be opened, or there is no display — the window then
    falls back to filenames/details only. Callers must keep a
    reference to the returned image or Tk will drop it.
    """
    # PhotoImage needs a Tk root; without one (headless) do not
    # even try — PIL would create a half-built image whose
    # destructor then complains on stderr.
    if tk._default_root is None:
        return None
    try:
        from PIL import Image, ImageTk
        with Image.open(path) as img:
            img.thumbnail((max_px, max_px))
            return ImageTk.PhotoImage(img.copy())
    except Exception:
        return None


class CompareWindow:
    """Show one comparable group at a time, side by side.

    Left and right each show a thumbnail (when Pillow and a
    display are available) plus name, size, date taken/modified
    and dimensions. "Keep left" keeps the left file where it is
    and moves the right file to _similar/ (similar pairs) or
    _duplicates/ (exact duplicates); "Keep right" does the
    opposite. Nothing is ever permanently deleted here. The
    window is only created when a display exists; all the
    decision logic lives in organiser.compare / gui.compare_keep,
    so headless tests cover it without opening a window.
    """

    def __init__(self, parent: tk.Tk, folder: str, pairs: list):
        self.folder = folder
        self.pairs = pairs
        self.index = 0
        self.images = []  # keep PhotoImage refs alive
        self.win = tk.Toplevel(parent)
        self.win.title("Compare images — keep one")
        self.win.geometry("720x560")
        self.title_var = tk.StringVar()
        tk.Label(self.win, textvariable=self.title_var,
                 font=("TkDefaultFont", 11, "bold")).pack(pady=5)
        self.frames = tk.Frame(self.win)
        self.frames.pack(fill="both", expand=True, padx=10)
        self.left = self._side_frame(self.frames, "Left")
        self.right = self._side_frame(self.frames, "Right")
        self.left.pack(side="left", fill="both", expand=True, padx=5)
        self.right.pack(side="right", fill="both", expand=True, padx=5)
        btns = tk.Frame(self.win)
        btns.pack(pady=10)
        tk.Button(btns, text="Keep left",
                  command=lambda: self.keep("left")).pack(side="left", padx=5)
        tk.Button(btns, text="Keep right",
                  command=lambda: self.keep("right")).pack(side="left", padx=5)
        tk.Button(btns, text="Skip this pair",
                  command=self.next_pair).pack(side="left", padx=5)
        tk.Button(btns, text="Close",
                  command=self.win.destroy).pack(side="left", padx=5)
        self.status_var = tk.StringVar()
        tk.Label(self.win, textvariable=self.status_var, anchor="w",
                 relief="sunken").pack(fill="x", padx=10, pady=(0, 10))
        self.show_pair()

    def _side_frame(self, parent, label: str):
        frame = tk.LabelFrame(parent, text=label)
        img_label = tk.Label(frame, text="(no preview)")
        img_label.pack(pady=5)
        details_var = tk.StringVar()
        tk.Label(frame, textvariable=details_var, justify="left",
                 wraplength=300).pack(pady=5)
        frame.img_label = img_label  # type: ignore[attr-defined]
        frame.details_var = details_var  # type: ignore[attr-defined]
        return frame

    def _fill_side(self, frame, path: Path) -> None:
        details = organiser.image_details(path)
        thumb = make_thumbnail(str(path))
        self.images.append(thumb)
        if thumb is not None:
            frame.img_label.config(image=thumb, text="")
        else:
            frame.img_label.config(
                image="", text="(preview unavailable — no Pillow / display)")
        dims = details["dimensions"] or "dimensions unknown"
        frame.details_var.set(
            f"{details['name']}\n"
            f"Size: {details['size']}\n"
            f"Date: {details['date']} ({details['date_source']})\n"
            f"Dimensions: {dims}\n"
            f"Modified: {details['modified']}")

    def show_pair(self) -> None:
        if self.index >= len(self.pairs):
            self.title_var.set("No more pairs to compare.")
            self.status_var.set("Done — all pairs reviewed.")
            return
        pair = self.pairs[self.index]
        members = pair["members"]
        self.title_var.set(
            f"Pair {self.index + 1} of {len(self.pairs)} "
            f"[{pair['kind']}: {pair['reason']}] — "
            f"{len(members)} file(s)")
        self._fill_side(self.left, members[0])
        if len(members) > 1:
            self._fill_side(self.right, members[1])
        else:
            self.right.details_var.set("(only one file in this group)")
        self.status_var.set(
            "Choose the one to keep — the other moves to "
            "_similar/ or _duplicates/, it is not deleted.")

    def keep(self, side: str) -> None:
        if self.index >= len(self.pairs):
            return
        pair = self.pairs[self.index]
        members = pair["members"]
        if len(members) < 2:
            self.next_pair()
            return
        keep_path, other_path = (members[0], members[1]) if side == "left" \
            else (members[1], members[0])
        holding = "_duplicates" if pair["kind"] == "duplicate" else "_similar"
        code, out = compare_keep(self.folder, str(keep_path),
                                 str(other_path), holding)
        self.status_var.set(out.strip().splitlines()[-1]
                            if out.strip() else f"Kept {keep_path.name}.")
        # If the group had more than 2 members, the remaining
        # members stay in the group for a further comparison.
        remaining = [m for m in members if m != other_path]
        if len(remaining) >= 2:
            self.pairs[self.index] = {**pair, "members": remaining}
            self.show_pair()
        else:
            self.next_pair()

    def next_pair(self) -> None:
        self.index += 1
        self.show_pair()


def open_compare_window(parent: tk.Tk, folder: str) -> str:
    """Open the side-by-side window for a folder, or say why not.

    Returns a short status string (shown in the main window).
    Headless callers should use compare_pairs() instead — this
    function needs a display, and raises TclError without one.
    """
    pairs = compare_pairs(folder)
    if not pairs:
        return "No comparable pairs found — run Similar / Duplicates first."
    CompareWindow(parent, folder, pairs)
    return f"Comparing {len(pairs)} group(s) side by side."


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
        self.pending_days: int = 30

        # -- Folder row ------------------------------------------------
        folder_frame = tk.Frame(root)
        folder_frame.pack(fill="x", padx=10, pady=(10, 5))
        tk.Label(folder_frame, text="Folder:").pack(side="left")
        self.folder_var = tk.StringVar(value=load_last_folder())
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
        tk.Button(action_frame, text="Sort Downloads",
                  command=self.on_sort_preview).pack(side="left", padx=2)
        tk.Button(action_frame, text="Similar",
                  command=self.on_similar_preview).pack(side="left", padx=2)
        self.apply_button = tk.Button(
            action_frame, text="Apply", state="disabled",
            command=self.on_apply)
        self.apply_button.pack(side="right", padx=2)
        tk.Button(action_frame, text="Clear",
                  command=self.clear_results).pack(side="right", padx=2)

        # -- More actions ------------------------------------------------
        more_frame = tk.Frame(root)
        more_frame.pack(fill="x", padx=10, pady=5)
        tk.Button(more_frame, text="Empty folders",
                  command=self.on_empty).pack(side="left", padx=2)
        tk.Button(more_frame, text="Large files",
                  command=self.on_large).pack(side="left", padx=2)
        tk.Button(more_frame, text="Rename (preview)",
                  command=self.on_rename_preview).pack(side="left", padx=2)
        tk.Button(more_frame, text="Content search",
                  command=self.on_content_search).pack(side="left", padx=2)
        tk.Button(more_frame, text="Export report",
                  command=self.on_export_report).pack(side="left", padx=2)
        tk.Button(more_frame, text="Undo (preview)",
                  command=self.on_undo_preview).pack(side="left", padx=2)
        tk.Button(more_frame, text="Compare side-by-side",
                  command=self.on_compare).pack(side="left", padx=2)

        # -- Takeout / changes / schedule --------------------------------
        v13_frame = tk.Frame(root)
        v13_frame.pack(fill="x", padx=10, pady=5)
        tk.Button(v13_frame, text="Takeout (preview)",
                  command=self.on_takeout_preview).pack(side="left", padx=2)
        tk.Button(v13_frame, text="What's changed",
                  command=self.on_changes).pack(side="left", padx=2)
        tk.Button(v13_frame, text="Schedule",
                  command=self.on_schedule).pack(side="left", padx=2)

        # -- Health check / broken shortcuts ---------------------------
        v14_frame = tk.Frame(root)
        v14_frame.pack(fill="x", padx=10, pady=5)
        tk.Button(v14_frame, text="Health check",
                  command=self.on_health).pack(side="left", padx=2)
        tk.Button(v14_frame, text="Broken shortcuts",
                  command=self.on_shortcuts_preview).pack(side="left", padx=2)
        tk.Label(v14_frame,
                 text="Health is read-only — it never runs repairs. "
                 "Broken shortcuts move to _broken-shortcuts/, never deleted.",
                 fg="grey").pack(side="left", padx=5)

        # -- Purge / retention -----------------------------------------
        purge_frame = tk.Frame(root)
        purge_frame.pack(fill="x", padx=10, pady=5)
        tk.Label(purge_frame,
                 text="Purge quarantine older than:").pack(side="left", padx=2)
        self.purge_days_var = tk.StringVar(value="30")
        tk.Entry(purge_frame, textvariable=self.purge_days_var,
                 width=5).pack(side="left", padx=2)
        tk.Label(purge_frame, text="days").pack(side="left", padx=2)
        tk.Button(purge_frame, text="Purge (preview)",
                  command=self.on_purge_preview).pack(side="left", padx=5)
        tk.Label(purge_frame,
                 text="Only _similar/ and _duplicates/; nothing is "
                 "deleted until you press Apply and confirm.",
                 fg="grey").pack(side="left", padx=5)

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
            save_last_folder(chosen)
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
        save_last_folder(folder)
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

    def on_sort_preview(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        _code, out = preview_sort(folder)
        self.show(out, "Sort preview — nothing moved. Press Apply to sort these files.")
        self.set_pending("sort", folder)

    def on_similar_preview(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        _code, out = similar_files(folder)
        self.show(out, "Similar-photo preview — nothing moved. Press Apply to move flagged files to _similar/.")
        self.set_pending("similar", folder)

    def on_empty(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        _code, out = empty_folders(folder)
        self.show(out, "Empty folders listed — nothing removed. Press Apply to remove the verified-empty folders.")
        self.set_pending("empty", folder)

    def on_large(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        _code, out = large_files(folder)
        self.show(out, "Large files listed.")
        self.set_pending(None, "")

    def on_rename_preview(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        _code, out = preview_rename(folder)
        self.show(out, "Rename preview — nothing renamed. Press Apply to rename.")
        self.set_pending("rename", folder)

    def on_content_search(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        text = self.search_var.get().strip()
        if not text:
            messagebox.showwarning(
                "File Organiser",
                "Type the text to look for in 'Name contains' first.")
            return
        _code, out = content_search(folder, text)
        self.show(out, "Content search done.")
        self.set_pending(None, "")

    def on_export_report(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        out = filedialog.asksaveasfilename(
            title="Export report as",
            initialfile="organiser-report.json",
            defaultextension=".json",
            filetypes=[("JSON", "*.json"), ("Text", "*.txt")])
        if not out:
            return
        _code, result = export_report(folder, out)
        self.show(result, f"Report exported to {out}.")

    def on_undo_preview(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        _code, out = undo_moves(folder)
        self.show(out, "Undo preview — nothing moved. Press Apply to undo these moves.")
        self.set_pending("undo", folder)

    def on_takeout_preview(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        _code, out = preview_takeout(folder)
        self.show(out, "Takeout preview — nothing moved. Press Apply to sort the export.")
        self.set_pending("takeout", folder)

    def on_changes(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        _code, out = preview_changes(folder)
        self.show(out, "What's changed — first run creates a snapshot; run again later to see changes.")
        self.set_pending(None, "")

    def on_health(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        _code, out = health_folder(folder)
        self.show(out, "Health check done — read-only, nothing was changed.")
        self.set_pending(None, "")

    def on_shortcuts_preview(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        _code, out = preview_shortcuts(folder)
        self.show(out, "Broken shortcuts preview — nothing moved. Press Apply to move broken ones to _broken-shortcuts/.")
        self.set_pending("shortcuts", folder)

    def on_schedule(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        _code, listed = schedule_list()
        _code, created = create_schedule(folder)
        self.show(listed + "\n" + created,
                  "Weekly preview script created — run the command shown to install it.")
        self.set_pending(None, "")

    def on_compare(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        try:
            status = open_compare_window(self.root, folder)
        except tk.TclError:
            status = ("Compare window needs a display — use "
                      "`compare` on the command line instead.")
        self.show(status + "\n", status)
        self.set_pending(None, "")

    def _purge_days(self) -> int | None:
        try:
            days = int(self.purge_days_var.get().strip())
        except ValueError:
            messagebox.showwarning(
                "File Organiser",
                "Purge days must be a whole number, e.g. 30.")
            return None
        if days < 0:
            messagebox.showwarning(
                "File Organiser",
                "Purge days must be 0 or more.")
            return None
        return days

    def on_purge_preview(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        days = self._purge_days()
        if days is None:
            return
        _code, out = preview_purge(folder, days)
        self.show(out, f"Purge preview ({days} days) — nothing deleted. "
                       "Press Apply and confirm to delete these files.")
        self.pending_days = days
        self.set_pending("purge", folder)

    def on_apply(self) -> None:
        if not self.pending_action:
            return
        action = self.pending_action
        folder = self.pending_folder
        questions = {
            "purge": ("PERMANENTLY DELETE the files shown in the Purge "
                      "preview?\n\nThese are files in _similar/ and "
                      "_duplicates/ older than "
                      f"{getattr(self, 'pending_days', 30)} days. "
                      "Deleted files cannot be recovered and cannot be "
                      "undone.\n\nOnly files inside those two folders "
                      "are ever deleted."),
            "organise": ("Move the files shown in the Organise preview?\n\n"
                         "Photos go to Photos/YYYY/MM/ and other files to "
                         "their type folders. Nothing is deleted."),
            "duplicates": ("Move the extra duplicate copies shown in the "
                           "preview to _duplicates/?\n\nThe earliest copy of "
                           "each group is kept. Nothing is deleted."),
            "sort": ("Sort the files shown in the preview into Music / "
                     "Games / Films / Work Files / Learning / Books / "
                     "Installers?\n\nNothing is deleted."),
            "rename": ("Rename the files shown in the preview?\n\n"
                       "Only the ' (1)' / ' - Copy' suffixes are removed. "
                       "Nothing is deleted."),
            "similar": ("Move the flagged similar / dark / blank photos "
                        "shown in the preview to _similar/?\n\nNothing is "
                        "deleted — check the preview first, this is a "
                        "heuristic."),
            "empty": ("Remove the empty folders shown in the preview?\n\n"
                      "Only folders verified to hold 0 files are removed. "
                      "Nothing else is deleted."),
            "undo": ("Move the files back to where they were, as shown in "
                     "the Undo preview?"),
            "takeout": ("Sort the Google Photos Takeout export shown in "
                        "the preview into Photos/YYYY/MM/ (and Videos/ "
                        "for videos), using the Takeout JSON sidecars "
                        "for the taken dates?\n\nThe JSON sidecars and "
                        "archive_browser.html stay where they are. "
                        "Nothing is deleted."),
            "shortcuts": ("Move the broken shortcuts shown in the preview "
                          "to _broken-shortcuts/?\n\nOnly shortcuts whose "
                          "target no longer exists are moved. Shortcuts "
                          "with an unknown target are listed, not moved. "
                          "Nothing is deleted."),
        }
        question = questions.get(action, "Apply this preview?")
        if not messagebox.askyesno("Apply — are you sure?", question):
            self.status_var.set("Apply cancelled — nothing moved.")
            return
        runners = {
            "organise": apply_organise,
            "duplicates": apply_duplicates,
            "sort": apply_sort,
            "rename": apply_rename,
            "similar": apply_similar,
            "empty": apply_empty_folders,
            "undo": apply_undo,
            "takeout": apply_takeout,
            "shortcuts": apply_shortcuts,
            "purge": lambda f: apply_purge(
                f, getattr(self, "pending_days", 30)),
        }
        _code, out = runners[action](folder)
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
