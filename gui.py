#!/usr/bin/env python3
"""
File Organiser — simple desktop GUI (Tkinter).

A windowed front end for organiser.py. It does NOT duplicate the
organise / duplicates / search / tag / report logic: every button
calls the same functions in organiser.py, with their output
captured and shown in the results area.

v1.5.0: buttons are grouped into labelled sections ("Tidy up",
"Photos", "Find things", "Check the PC", "Finish — apply, undo
or clear", "Clean up safely — purge"), and every button has a
short plain-English description underneath it, from the
BUTTON_DESCRIPTIONS table below. No button was removed and
no handler or safety rule changed.

v1.7.0: a warmer, less clinical look — a friendly header,
warm cream background, terracotta accent for the main
actions (Organise / Apply), softer section headings and
more breathing room. No button, description, handler or
safety rule changed; only colours, fonts and spacing. Also
new in v1.7.0: a "Photo viewer" button in the Photos
section — step through a folder's photos two at a time,
side by side, keeping the better one (see PhotoViewerWindow);
and a "Photo gallery" button — a grid of thumbnails with a
hover preview (see GalleryWindow).

v1.6.0: a new "Advanced — fixer & useful tools" section with
Repair guide, Zero-byte files, Long paths, Wrong dates,
Duplicate folders, Backup manifest and Windows repair
commands. Repair guide fixes what Health check found (empty
folders, broken shortcuts, old installers to an archive
folder) — preview first, nothing deleted. Windows system
repairs (sfc, DISM, chkdsk, Memory Diagnostic, SMART) are
never run by the tool: the "Windows repair commands" window
shows the exact command, what it does and what it needs, with
a Copy button for each, so Neil runs it himself from an Admin
prompt.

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
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext

# Make sure organiser.py (in the same folder as this file) can be
# imported whether the GUI is run from this folder or elsewhere.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import organiser  # noqa: E402  (import after sys.path setup)

__version__ = "1.7.0"


# ---------------------------------------------------------------------------
# Look and feel (v1.7.0) — warm, not clinical
# ---------------------------------------------------------------------------
# One palette, used everywhere in the window, so the look stays
# consistent. Warm cream background, soft white cards, dark warm
# brown text (good contrast, never grey-on-grey), a terracotta
# accent for the two main actions (Organise / Apply), and a
# muted warm brown for the small description lines. All text
# is 9pt or larger. Plain tk widgets are used throughout (no
# ttk theme to go missing on Windows), and the rounded feel
# comes from flat buttons with generous padding rather than
# from any widget Tkinter cannot draw.
THEME = {
    "bg": "#FBF3E4",          # warm cream — window background
    "surface": "#FFFDF7",     # soft white — section cards
    "header_bg": "#8A4B1F",   # warm brown — header band
    "header_fg": "#FFF6E8",   # cream — header title
    "header_sub_fg": "#F5D9B8",  # pale peach — header subtitle
    "text": "#3B2F2F",        # dark warm brown — main text
    "muted": "#6B5D4F",       # warm brown-grey — descriptions
    "heading": "#8A4B1F",     # warm brown — section headings
    "accent": "#B4551F",      # terracotta — primary buttons
    "accent_active": "#96461A",
    "accent_fg": "#FFFFFF",
    "button_bg": "#F6EAD3",   # warm sand — ordinary buttons
    "button_active": "#EEDDC0",
    "button_border": "#D9C4A3",
    "results_bg": "#FFFDF7",
    "status_bg": "#F3E8D3",
}
# The two actions that do the main work get the accent colour.
PRIMARY_BUTTONS = {"Organise (preview)", "Apply"}


# ---------------------------------------------------------------------------
# Button descriptions (v1.5.0)
# ---------------------------------------------------------------------------
# One short, plain-English line under every action button, so a
# first-time user knows what it does before clicking. Each is
# about 5–12 words, no jargon. The GUI builds the labels from
# this table, so the text in the window and the text in the
# README / tests always agree. Keys are the exact button texts.
BUTTON_DESCRIPTIONS = {
    "Organise (preview)": "Show how files would be sorted into folders. Nothing moves yet.",
    "Duplicates": "Find exact copies of the same file, so you can keep one.",
    "Report": "A simple summary: how many files, how big, what types.",
    "Sort Downloads": "Sort a messy Downloads folder into Music, Games, Films and more.",
    "Similar": "Find photos taken together, and dark or blank ones.",
    "Apply": "Carry out the preview you just saw, after you confirm.",
    "Clear": "Empty the results box below. Your files are not touched.",
    "Empty folders": "List folders with nothing in them, so you can remove them.",
    "Large files": "List the biggest files and old installers taking up space.",
    "Rename (preview)": "Show tidy new names, removing ' (1)' and ' - Copy'.",
    "Content search": "Find files that contain a word or phrase inside them.",
    "Export report": "Save the folder summary as a file to keep or share.",
    "Undo (preview)": "Go back to an earlier state, move files back where they were.",
    "Compare side-by-side": "View two similar photos next to each other and pick which to keep.",
    "Photo gallery": "See all photos in a folder as thumbnails, hover to enlarge.",
    "Photo viewer": "Step through photos two at a time, keep the better one.",
    "Google Drive Photos": "Open your Google Photos online, or link a local Drive folder.",
    "Takeout (preview)": "Sort a Google Photos Takeout download into date folders.",
    "What's changed": "See what is new, moved or gone since the last check.",
    "Schedule": "Set up a weekly preview report that runs by itself.",
    "Health check": "Check disk space and PC health. Read-only, changes nothing.",
    "Broken shortcuts": "Find shortcuts that point to files that are gone.",
    "Purge (preview)": "Delete old files in _similar/ and _duplicates/ for good.",
    "Search": "Find files by name or file type. Nothing is moved.",
    "Add tag": "Stick a word label on a file, like 'holiday' or 'work'.",
    "Find tag": "Show every file with the tag word you typed.",
    "Browse…": "Pick a folder on your computer to work on.",
    "Browse file…": "Pick the file you want to tag.",
    "Repair guide": "Fix what Health check found, step by step. Nothing runs unseen.",
    "Zero-byte files": "Find files with nothing in them, and move them aside.",
    "Long paths": "Find names too long for Windows, or with banned characters.",
    "Wrong dates": "Find photos with a wrong date, and fix it from the photo.",
    "Duplicate folders": "Find folders with the same name in different places.",
    "Backup manifest": "Save a list of every file, size and fingerprint.",
    "Windows repair commands": "Copy the exact Windows repair commands to run yourself.",
}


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


def viewer_pairs(folder: str, mode: str = "compare",
                 source: str = "both") -> list:
    """Pairs the Photo viewer steps through (structured, not text).

    Returns organiser.build_viewer_pairs() output: a list of
    {"kind", "reason", "left": Path, "right": Path | None}.
    Headless-safe — no window or display is needed; thumbnails
    are only made inside the viewer window itself, when it is
    opened.
    """
    return organiser.build_viewer_pairs(Path(folder).resolve(), mode, source)


def viewer_keep(folder: str, keep: str, other: str,
                holding: str = "_similar") -> tuple[int, str]:
    """Keep one file, move the other to _similar/_duplicates/."""
    return run_cli(["viewer", folder, "--keep", keep, "--move", other,
                    "--holding", holding, "--apply"])


def gallery_photos(folder: str) -> list:
    """All photos directly in `folder`, sorted by name.

    Headless-safe — returns a list of Paths, no window needed.
    The gallery window loads thumbnails for these in batches.
    """
    return organiser.list_gallery_photos(Path(folder).resolve())


def gallery_details(path: str) -> dict:
    """Name / size / date / dimensions for one gallery photo."""
    return organiser.image_details(Path(path))


def gallery_count(folder: str) -> int:
    """How many photos the gallery would show for `folder`."""
    return len(gallery_photos(folder))


def drive_photos_folder() -> str:
    """The linked local Google Drive photos folder, or ""."""
    return organiser.load_drive_photos_folder(GUI_CONFIG_FILE)


def drive_photos_link(folder: str) -> str:
    """Link a local folder as the Google Drive photos folder."""
    return organiser.save_drive_photos_folder(folder, GUI_CONFIG_FILE)


def drive_photos_status() -> dict:
    """Linked folder, whether it exists, photo count, browser links."""
    return organiser.drive_photos_status(GUI_CONFIG_FILE)


def drive_photos_open() -> list:
    """Open Google Photos and Google Drive in the browser."""
    return organiser.open_drive_photos_links()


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


def preview_repair(folder: str) -> tuple[int, str]:
    """Dry-run preview of the guided repair for a folder."""
    return run_cli(["repair", folder])


def apply_repair(folder: str) -> tuple[int, str]:
    """Do the safe repairs: empty folders removed, broken
    shortcuts moved, old installers moved to _archive/."""
    return run_cli(["repair", folder, "--apply"])


def zerobyte_files(folder: str) -> tuple[int, str]:
    """Preview zero-byte files in a folder."""
    return run_cli(["zerobyte", folder])


def apply_zerobyte(folder: str) -> tuple[int, str]:
    """Move zero-byte files to _zero-byte/ (never delete)."""
    return run_cli(["zerobyte", folder, "--apply"])


def longpaths_files(folder: str) -> tuple[int, str]:
    """List files with a too-long path or a banned name."""
    return run_cli(["longpaths", folder])


def wrong_dates(folder: str) -> tuple[int, str]:
    """Preview files with a wrong-looking date."""
    return run_cli(["dates", folder])


def apply_dates(folder: str) -> tuple[int, str]:
    """Fix fixable dates from the photo's own taken date."""
    return run_cli(["dates", folder, "--apply"])


def duplicate_folders(folder: str) -> tuple[int, str]:
    """List folder names used in more than one place."""
    return run_cli(["dupfolders", folder])


def export_manifest(folder: str, out: str) -> tuple[int, str]:
    """Write a backup manifest (files + sizes + MD5s) to `out`."""
    return run_cli(["manifest", folder, "--export", out])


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
    # Keep the other keys in the settings file (in particular
    # the Google Drive Photos link) — v1.7.0 used to overwrite
    # the whole file with only "last_folder", which wiped it.
    try:
        data = json.loads(GUI_CONFIG_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    data["last_folder"] = folder
    try:
        GUI_CONFIG_FILE.write_text(
            json.dumps(data, indent=2), encoding="utf-8")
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
        self.win.configure(bg=THEME["bg"])
        self.title_var = tk.StringVar()
        tk.Label(self.win, textvariable=self.title_var,
                 bg=THEME["bg"], fg=THEME["heading"],
                 font=("TkDefaultFont", 11, "bold")).pack(pady=5)
        self.frames = tk.Frame(self.win, bg=THEME["bg"])
        self.frames.pack(fill="both", expand=True, padx=10)
        self.left = self._side_frame(self.frames, "Left")
        self.right = self._side_frame(self.frames, "Right")
        self.left.pack(side="left", fill="both", expand=True, padx=5)
        self.right.pack(side="right", fill="both", expand=True, padx=5)
        btns = tk.Frame(self.win, bg=THEME["bg"])
        btns.pack(pady=10)
        for _text, _cmd in (("Keep left", lambda: self.keep("left")),
                            ("Keep right", lambda: self.keep("right"))):
            tk.Button(btns, text=_text, command=_cmd,
                      bg=THEME["accent"], fg=THEME["accent_fg"],
                      activebackground=THEME["accent_active"],
                      relief="flat", bd=1, padx=10, pady=4).pack(side="left", padx=5)
        tk.Button(btns, text="Skip this pair",
                  bg=THEME["button_bg"], fg=THEME["text"],
                  relief="flat", bd=1, padx=10, pady=4,
                  command=self.next_pair).pack(side="left", padx=5)
        tk.Button(btns, text="Close",
                  bg=THEME["button_bg"], fg=THEME["text"],
                  relief="flat", bd=1, padx=10, pady=4,
                  command=self.win.destroy).pack(side="left", padx=5)
        self.status_var = tk.StringVar()
        tk.Label(self.win, textvariable=self.status_var, anchor="w",
                 bg=THEME["status_bg"], fg=THEME["text"],
                 relief="flat").pack(fill="x", padx=10, pady=(0, 10))
        self.show_pair()

    def _side_frame(self, parent, label: str):
        frame = tk.LabelFrame(parent, text=label, bg=THEME["surface"],
                              fg=THEME["heading"],
                              font=("TkDefaultFont", 11, "bold"))
        img_label = tk.Label(frame, text="(no preview)",
                             bg=THEME["surface"], fg=THEME["text"])
        img_label.pack(pady=5)
        details_var = tk.StringVar()
        tk.Label(frame, textvariable=details_var, justify="left",
                 bg=THEME["surface"], fg=THEME["text"],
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
# Photo viewer window (v1.7.0)
# ---------------------------------------------------------------------------

class PhotoViewerWindow:
    """Step through a folder's photos two at a time, side by side.

    A separate window from the Compare window: Compare shows
    one group and asks which to keep, then moves on; the
    viewer is for previewing — Previous / Next pair buttons
    step through every pair in the folder, in order, and the
    mode can be switched at the top of the window without
    closing it: "Similar & duplicate pairs" (only groups from
    find_compare_pairs, expanded into adjacent pairs) or
    "Browse all photos" (every photo in the folder, two at a
    time, in name order).

    Each side shows a large preview (480px when Pillow and a
    display are available) plus name, size, date taken /
    modified and dimensions, exactly like the Compare window.
    "Keep left" / "Keep right" keeps that file where it is
    and moves the other to _similar/ (similar or browse
    pairs) or _duplicates/ (exact duplicates), through the
    same compare logic — nothing is ever permanently deleted,
    the move is logged for undo and tags follow the file.
    "Skip pair" leaves both files alone. A pair whose file
    was already moved away by an earlier Keep is skipped
    automatically, in either direction. The window is only
    created when a display exists; all the decision logic
    lives in organiser.viewer / gui.viewer_keep, so headless
    tests cover it without opening a window.
    """

    def __init__(self, parent: tk.Tk, folder: str, mode: str = "compare"):
        self.folder = folder
        self.mode = mode
        self.pairs = []
        self.index = 0
        self.images = []  # keep PhotoImage refs alive
        self.win = tk.Toplevel(parent)
        self.win.title("Photo viewer — step through two at a time")
        self.win.geometry("900x680")
        self.win.configure(bg=THEME["bg"])
        # Mode switch at the top — no need to close and reopen.
        mode_frame = tk.Frame(self.win, bg=THEME["bg"])
        mode_frame.pack(fill="x", padx=10, pady=(8, 0))
        self.mode_var = tk.StringVar(value=mode)
        for _text, _value in (
                ("Similar & duplicate pairs", "compare"),
                ("Browse all photos in folder", "browse")):
            tk.Radiobutton(mode_frame, text=_text,
                           variable=self.mode_var, value=_value,
                           bg=THEME["bg"], fg=THEME["text"],
                           selectcolor=THEME["surface"],
                           activebackground=THEME["bg"],
                           command=self._change_mode).pack(
                side="left", padx=5)
        self.title_var = tk.StringVar()
        tk.Label(self.win, textvariable=self.title_var,
                 bg=THEME["bg"], fg=THEME["heading"],
                 font=("TkDefaultFont", 11, "bold")).pack(pady=5)
        self.frames = tk.Frame(self.win, bg=THEME["bg"])
        self.frames.pack(fill="both", expand=True, padx=10)
        self.left = self._side_frame(self.frames, "Left")
        self.right = self._side_frame(self.frames, "Right")
        self.left.pack(side="left", fill="both", expand=True, padx=5)
        self.right.pack(side="right", fill="both", expand=True, padx=5)
        btns = tk.Frame(self.win, bg=THEME["bg"])
        btns.pack(pady=10)
        self.prev_btn = tk.Button(
            btns, text="← Previous pair", command=self.prev_pair,
            bg=THEME["button_bg"], fg=THEME["text"],
            relief="flat", bd=1, padx=10, pady=4)
        self.prev_btn.pack(side="left", padx=5)
        self.next_btn = tk.Button(
            btns, text="Next pair →", command=self.next_pair,
            bg=THEME["button_bg"], fg=THEME["text"],
            relief="flat", bd=1, padx=10, pady=4)
        self.next_btn.pack(side="left", padx=5)
        self.keep_left_btn = tk.Button(
            btns, text="Keep left", command=lambda: self.keep("left"),
            bg=THEME["accent"], fg=THEME["accent_fg"],
            activebackground=THEME["accent_active"],
            relief="flat", bd=1, padx=10, pady=4)
        self.keep_left_btn.pack(side="left", padx=5)
        self.keep_right_btn = tk.Button(
            btns, text="Keep right", command=lambda: self.keep("right"),
            bg=THEME["accent"], fg=THEME["accent_fg"],
            activebackground=THEME["accent_active"],
            relief="flat", bd=1, padx=10, pady=4)
        self.keep_right_btn.pack(side="left", padx=5)
        tk.Button(btns, text="Skip pair",
                  bg=THEME["button_bg"], fg=THEME["text"],
                  relief="flat", bd=1, padx=10, pady=4,
                  command=self.next_pair).pack(side="left", padx=5)
        tk.Button(btns, text="Close",
                  bg=THEME["button_bg"], fg=THEME["text"],
                  relief="flat", bd=1, padx=10, pady=4,
                  command=self.win.destroy).pack(side="left", padx=5)
        self.status_var = tk.StringVar()
        tk.Label(self.win, textvariable=self.status_var, anchor="w",
                 bg=THEME["status_bg"], fg=THEME["text"],
                 relief="flat").pack(fill="x", padx=10, pady=(0, 10))
        self._load_pairs()
        self.show_pair()

    def _side_frame(self, parent, label: str):
        frame = tk.LabelFrame(parent, text=label, bg=THEME["surface"],
                              fg=THEME["heading"],
                              font=("TkDefaultFont", 11, "bold"))
        img_label = tk.Label(frame, text="(no preview)",
                             bg=THEME["surface"], fg=THEME["text"])
        img_label.pack(pady=5)
        details_var = tk.StringVar()
        tk.Label(frame, textvariable=details_var, justify="left",
                 bg=THEME["surface"], fg=THEME["text"],
                 wraplength=400).pack(pady=5)
        frame.img_label = img_label  # type: ignore[attr-defined]
        frame.details_var = details_var  # type: ignore[attr-defined]
        return frame

    def _fill_side(self, frame, path: Path) -> None:
        details = organiser.image_details(path)
        thumb = make_thumbnail(str(path), organiser.VIEWER_THUMB_PX)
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

    def _load_pairs(self) -> None:
        """(Re)build the pair list for the current mode."""
        self.pairs = viewer_pairs(self.folder, self.mode)
        self.index = 0

    def _change_mode(self) -> None:
        """Switch compare / browse without closing the window."""
        self.mode = self.mode_var.get()
        self._load_pairs()
        self.show_pair()

    @staticmethod
    def _pair_available(pair: dict) -> bool:
        """True when both files of a pair are still in place.

        A pair whose file was moved away by an earlier Keep
        is no longer available — the viewer skips it instead
        of showing a file that is gone. A browse pair with no
        second photo (odd photo at the end) counts as
        available as long as its one photo is still there.
        """
        left = pair["left"]
        if left is None or not Path(left).is_file():
            return False
        right = pair.get("right")
        return right is None or Path(right).is_file()

    def show_pair(self) -> None:
        # Skip pairs decided already (a member moved away).
        while self.index < len(self.pairs) and not \
                self._pair_available(self.pairs[self.index]):
            self.index += 1
        if self.index >= len(self.pairs):
            self.title_var.set("No more pairs to view.")
            self.status_var.set(
                "Done — all pairs reviewed. Close the window, or "
                "switch mode above to view the folder another way.")
            self.keep_left_btn.config(state="disabled")
            self.keep_right_btn.config(state="disabled")
            return
        pair = self.pairs[self.index]
        self.title_var.set(
            f"Pair {self.index + 1} of {len(self.pairs)} "
            f"[{pair['kind']}: {pair['reason']}] — "
            f"{'compare mode' if self.mode == 'compare' else 'browse mode'}")
        self._fill_side(self.left, pair["left"])
        if pair["right"] is None:
            self.right.img_label.config(
                image="", text="(no second photo)")
            self.right.details_var.set(
                "(last photo in the folder — shown on its own)")
            self.keep_left_btn.config(state="disabled")
            self.keep_right_btn.config(state="disabled")
        else:
            self._fill_side(self.right, pair["right"])
            self.keep_left_btn.config(state="normal")
            self.keep_right_btn.config(state="normal")
        self.status_var.set(
            "Choose the one to keep — the other moves to "
            "_similar/ or _duplicates/, it is not deleted. "
            "Skip leaves both where they are.")

    def keep(self, side: str) -> None:
        if self.index >= len(self.pairs):
            return
        pair = self.pairs[self.index]
        if pair.get("right") is None:
            self.status_var.set("Nothing to compare for this photo.")
            return
        keep_path, other_path = (pair["left"], pair["right"]) \
            if side == "left" else (pair["right"], pair["left"])
        holding = "_duplicates" if pair["kind"] == "duplicate" \
            else "_similar"
        code, out = viewer_keep(self.folder, str(keep_path),
                                str(other_path), holding)
        self.status_var.set(out.strip().splitlines()[-1]
                            if out.strip() else f"Kept {keep_path.name}.")
        # The moved file is gone, so this pair (and any later
        # pair holding that file) is skipped by show_pair.
        self.next_pair()

    def prev_pair(self) -> None:
        # Walk back to the nearest pair still in place.
        self.index -= 1
        while self.index > 0 and not \
                self._pair_available(self.pairs[self.index]):
            self.index -= 1
        if self.index < 0:
            self.index = 0
        self.show_pair()

    def next_pair(self) -> None:
        self.index += 1
        self.show_pair()


def open_viewer_window(parent: tk.Tk, folder: str,
                       mode: str = "compare") -> str:
    """Open the side-by-side photo viewer, or say why not.

    Returns a short status string (shown in the main window).
    Headless callers should use viewer_pairs() instead — this
    function needs a display, and raises TclError without one.
    """
    pairs = viewer_pairs(folder, mode)
    if not pairs:
        if mode == "browse":
            return "No photos in this folder — nothing to view."
        return ("No comparable pairs found — run Similar / Duplicates "
                "first, or switch to browse mode in the viewer.")
    PhotoViewerWindow(parent, folder, mode)
    return (f"Photo viewer: {len(pairs)} pair(s) — Previous / Next "
            "to step through, Keep to pick one.")


# ---------------------------------------------------------------------------
# Photo gallery window (v1.7.0)
# ---------------------------------------------------------------------------

class GalleryWindow:
    """Scrollable grid of thumbnails for one folder's photos.

    Thumbnails are 120px (organiser.GALLERY_THUMB_PX) and are
    loaded in small batches (organiser.GALLERY_BATCH at a time,
    via after(), so the window opens at once and fills in —
    a folder with hundreds of photos does not freeze while
    they are all decoded). A photo Pillow cannot open shows a
    "(no preview)" placeholder with its filename underneath,
    and is never dropped from the grid.

    Hover: moving the mouse over a thumbnail opens a floating
    preview window next to the cursor with a ~400px version of
    that photo plus its name, size, date and dimensions.
    Moving away closes it. The preview is a separate floating
    window (overrideredirect), never a resized grid cell, so
    hovering cannot shift, reflow or resize the grid. If there
    is no Pillow / display, no preview image is made and the
    hover window shows the details text only.

    Click: clicking a thumbnail opens a details window for
    that photo (large preview + name, size, date taken /
    modified, dimensions) with a "Compare this photo" button:
    if the photo belongs to a similar/duplicate pair, that
    opens the existing CompareWindow on that pair; otherwise
    it says so. The gallery itself never moves, renames or
    deletes anything — only the Compare window's Keep buttons
    move a file, to _similar/ or _duplicates/, as before.
    """

    def __init__(self, parent: tk.Tk, folder: str, photos: list):
        self.folder = folder
        self.photos = list(photos)
        self.images = []       # keep grid PhotoImage refs alive
        self.hover_image = None  # keep hover PhotoImage ref alive
        self.hover_win = None
        self.loaded = 0        # thumbnails loaded so far
        self.win = tk.Toplevel(parent)
        self.win.title(f"Photo gallery — {folder}")
        self.win.geometry("760x560")
        self.win.configure(bg=THEME["bg"])
        self.count_var = tk.StringVar()
        self.count_var.set(
            f"{len(self.photos)} photo(s) in this folder — "
            f"hover over a thumbnail to enlarge it, click one for details.")
        tk.Label(self.win, textvariable=self.count_var, anchor="w",
                 bg=THEME["bg"], fg=THEME["heading"],
                 font=("TkDefaultFont", 10, "bold"),
                 wraplength=740, justify="left").pack(
            fill="x", padx=10, pady=(8, 4))
        # Scrollable grid: a Canvas holding a Frame, with a
        # vertical scrollbar. The grid Frame is 3 columns wide.
        self.canvas = tk.Canvas(self.win, bg=THEME["bg"],
                                highlightthickness=0)
        scrollbar = tk.Scrollbar(self.win, orient="vertical",
                                 command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True,
                         padx=(10, 0), pady=(0, 5))
        self.grid_frame = tk.Frame(self.canvas, bg=THEME["bg"])
        self.canvas.create_window((0, 0), window=self.grid_frame,
                                  anchor="nw")
        self.grid_frame.bind(
            "<Configure>",
            lambda _e: self.canvas.configure(
                scrollregion=self.canvas.bbox("all")))
        for col in range(3):
            self.grid_frame.columnconfigure(col, weight=1)
        self.status_var = tk.StringVar(value="Loading thumbnails…")
        tk.Label(self.win, textvariable=self.status_var, anchor="w",
                 bg=THEME["status_bg"], fg=THEME["text"],
                 relief="flat").pack(fill="x", padx=10, pady=(0, 10))
        self._load_batch()

    # -- lazy loading ------------------------------------------------
    def _load_batch(self) -> None:
        """Load the next batch of thumbnails, then schedule the next.

        One batch per after() tick keeps the window responsive.
        When the last batch is done the status line says so.
        """
        start = self.loaded
        end = min(len(self.photos), start + organiser.GALLERY_BATCH)
        for i in range(start, end):
            self._add_cell(self.photos[i], i)
        self.loaded = end
        if self.loaded < len(self.photos):
            self.count_var.set(
                f"{len(self.photos)} photo(s) in this folder — "
                f"showing {self.loaded} so far, loading the rest…")
            self.win.after(10, self._load_batch)
        else:
            self.status_var.set(
                f"Showing {len(self.photos)} photo(s). "
                "Hover to enlarge, click for details.")

    def _add_cell(self, path: Path, index: int) -> None:
        cell = tk.Frame(self.grid_frame, bg=THEME["surface"],
                        relief="flat", bd=1)
        cell.grid(row=index // 3, column=index % 3,
                  padx=6, pady=6, sticky="nsew")
        thumb = make_thumbnail(str(path), organiser.GALLERY_THUMB_PX)
        self.images.append(thumb)
        img_label = tk.Label(cell, bg=THEME["surface"], fg=THEME["text"])
        if thumb is not None:
            img_label.config(image=thumb, text="")
        else:
            img_label.config(image="", text="(no preview)")
        img_label.pack(pady=(6, 2))
        name_label = tk.Label(cell, text=path.name, bg=THEME["surface"],
                              fg=THEME["text"],
                              font=("TkDefaultFont", 9), wraplength=160)
        name_label.pack(pady=(0, 6))
        # Hover and click on both the thumbnail and its name,
        # so the whole cell responds.
        for widget in (cell, img_label, name_label):
            widget.bind("<Enter>",
                        lambda e, p=path: self.show_hover_preview(p, e))
            widget.bind("<Leave>", lambda e: self.hide_hover_preview())
            widget.bind("<Motion>",
                        lambda e: self._move_hover_preview(e))
            widget.bind("<Button-1>",
                        lambda e, p=path: self.show_details(p))

    # -- hover preview -------------------------------------------------
    def show_hover_preview(self, path: Path, event=None) -> None:
        """Open (or move) the floating enlarged preview for `path`.

        Headless-safe: returns at once when there is no display.
        The preview is a borderless floating window next to the
        cursor, showing a ~400px thumbnail plus the photo's
        details. It never resizes a grid cell.
        """
        if tk._default_root is None:
            return
        try:
            self.hide_hover_preview()
            details = organiser.image_details(path)
            win = tk.Toplevel(self.win)
            win.overrideredirect(True)
            win.configure(bg=THEME["surface"])
            win.attributes("-topmost", True)
            thumb = make_thumbnail(str(path), organiser.GALLERY_HOVER_PX)
            self.hover_image = thumb
            if thumb is not None:
                tk.Label(win, image=thumb, bg=THEME["surface"]).pack(
                    padx=6, pady=(6, 2))
            dims = details["dimensions"] or "dimensions unknown"
            tk.Label(win,
                     text=f"{details['name']}\n"
                          f"Size: {details['size']}  •  "
                          f"Date: {details['date']} "
                          f"({details['date_source']})\n"
                          f"Dimensions: {dims}",
                     bg=THEME["surface"], fg=THEME["text"],
                     font=("TkDefaultFont", 9), justify="left",
                     wraplength=380).pack(padx=6, pady=(0, 6))
            self.hover_win = win
            self._place_hover_preview(event)
        except tk.TclError:
            self.hover_win = None

    def _place_hover_preview(self, event=None) -> None:
        """Put the hover window next to the cursor, on screen."""
        if self.hover_win is None:
            return
        try:
            x = (event.x_root + 20) if event is not None else 100
            y = (event.y_root + 20) if event is not None else 100
            # Keep the ~400px preview on screen where possible.
            sw = self.hover_win.winfo_screenwidth()
            sh = self.hover_win.winfo_screenheight()
            if x + 430 > sw:
                x = max(0, sw - 430)
            if y + 470 > sh:
                y = max(0, sh - 470)
            self.hover_win.geometry(f"+{x}+{y}")
        except tk.TclError:
            pass

    def _move_hover_preview(self, event=None) -> None:
        """Follow the cursor while hovering (cheap reposition)."""
        if self.hover_win is not None:
            self._place_hover_preview(event)

    def hide_hover_preview(self) -> None:
        """Close the floating preview, if one is open."""
        if self.hover_win is not None:
            try:
                self.hover_win.destroy()
            except tk.TclError:
                pass
            self.hover_win = None
            self.hover_image = None

    # -- click: details + compare --------------------------------------
    def show_details(self, path: Path) -> None:
        """Details window for one photo, with a Compare button."""
        self.hide_hover_preview()
        details = organiser.image_details(path)
        win = tk.Toplevel(self.win)
        win.title(details["name"])
        win.geometry("520x560")
        win.configure(bg=THEME["bg"])
        thumb = make_thumbnail(str(path), organiser.GALLERY_HOVER_PX)
        self.images.append(thumb)
        if thumb is not None:
            tk.Label(win, image=thumb, bg=THEME["bg"]).pack(pady=10)
        else:
            tk.Label(win, text="(no preview — no Pillow / display)",
                     bg=THEME["bg"], fg=THEME["text"]).pack(pady=10)
        dims = details["dimensions"] or "dimensions unknown"
        tk.Label(win,
                 text=f"{details['name']}\n"
                      f"Size: {details['size']}\n"
                      f"Date: {details['date']} ({details['date_source']})\n"
                      f"Dimensions: {dims}\n"
                      f"Modified: {details['modified']}",
                 bg=THEME["bg"], fg=THEME["text"],
                 font=("TkDefaultFont", 10), justify="left").pack(pady=5)
        status_var = tk.StringVar(value="")
        tk.Label(win, textvariable=status_var, anchor="w",
                 bg=THEME["status_bg"], fg=THEME["text"],
                 wraplength=480, justify="left").pack(
            fill="x", padx=10, pady=5)

        def _compare():
            pairs = [p for p in compare_pairs(self.folder)
                     if path in [m.resolve() for m in p["members"]]]
            if not pairs:
                status_var.set(
                    "No similar or duplicate pair for this photo — "
                    "run Similar / Duplicates first.")
                return
            CompareWindow(win, self.folder, pairs)
            status_var.set(f"Comparing {len(pairs)} group(s) "
                           "for this photo.")

        tk.Button(win, text="Compare this photo",
                  bg=THEME["accent"], fg=THEME["accent_fg"],
                  activebackground=THEME["accent_active"],
                  relief="flat", bd=1, padx=10, pady=4,
                  command=_compare).pack(pady=5)
        tk.Button(win, text="Close",
                  bg=THEME["button_bg"], fg=THEME["text"],
                  relief="flat", bd=1, padx=10, pady=4,
                  command=win.destroy).pack(pady=5)


def open_gallery_window(parent: tk.Tk, folder: str) -> str:
    """Open the photo gallery for a folder, or say why not.

    Returns a short status string (shown in the main window).
    Headless callers should use gallery_photos() instead — this
    function needs a display, and raises TclError without one.
    The gallery never moves or deletes anything.
    """
    photos = gallery_photos(folder)
    if not photos:
        return "No photos in this folder — nothing to show in the gallery."
    GalleryWindow(parent, folder, photos)
    return f"Photo gallery: {len(photos)} photo(s) — hover to enlarge, click for details."


def open_drive_photos_window(parent: tk.Tk, linked_folder: str = "",
                             current_folder: str = "") -> str:
    """Window with the two Google Drive Photos options.

    (a) Open Google Photos / Google Drive in the browser — a
    link, not a download; Neil signs in to Google there.
    (b) Link a local folder (the one Google Drive for desktop
    syncs photos into), saved in ~/.file-organiser.json, so
    the Photo gallery / viewer can show those photos.
    If a folder is already linked and exists, the "View linked
    photos" button opens the gallery on it. Returns a short
    status string. Needs a display (raises TclError without
    one); headless callers use drive_photos_status() instead.
    Nothing is moved, renamed, deleted or downloaded here.
    """
    status = drive_photos_status()
    win = tk.Toplevel(parent)
    win.title("Google Drive Photos")
    win.geometry("640x420")
    win.configure(bg=THEME["bg"])
    msg_var = tk.StringVar(value="")
    if status["linked_folder"] and status["exists"]:
        msg_var.set(f"Linked folder: {status['linked_folder']} "
                    f"({status['photo_count']} photo(s)).")
    elif status["linked_folder"]:
        msg_var.set(f"Linked folder: {status['linked_folder']} — "
                    "not found on this computer. Link it again below.")
    else:
        msg_var.set("No local Google Drive photos folder linked yet.")
    tk.Label(win, text="Google Drive Photos", font=("TkDefaultFont", 14, "bold"),
             bg=THEME["bg"], fg=THEME["heading"]).pack(
        anchor="w", padx=12, pady=(10, 0))
    tk.Label(win, text="This does not download or sync from Google by "
             "itself. It either opens your photos in your browser "
             "(sign in to Google there, as usual), or links a folder "
             "on this PC that Google Drive for desktop already syncs "
             "your photos into — then the Photo gallery shows them "
             "just like local photos.",
             wraplength=600, justify="left",
             bg=THEME["bg"], fg=THEME["text"]).pack(
        anchor="w", padx=12, pady=(6, 8))
    tk.Label(win, textvariable=msg_var, wraplength=600, justify="left",
             bg=THEME["bg"], fg=THEME["text"],
             font=("TkDefaultFont", 10, "bold")).pack(
        anchor="w", padx=12, pady=(0, 8))

    def _link_folder() -> None:
        picked = filedialog.askdirectory(
            title="Pick your local Google Drive photos folder",
            initialdir=current_folder or None)
        if not picked:
            return
        try:
            saved = drive_photos_link(picked)
        except ValueError as exc:
            msg_var.set(str(exc))
            return
        count = organiser.gallery_count(saved)
        msg_var.set(f"Linked: {saved} ({count} photo(s)).")
        win.update_idletasks()

    def _view_linked() -> None:
        folder = drive_photos_folder()
        if folder and Path(folder).is_dir():
            open_gallery_window(win, folder)
        else:
            msg_var.set("No linked folder to view yet — link one first.")

    for label, command in [
            ("Open Google Photos in browser", lambda: webbrowser.open(
                organiser.GOOGLE_PHOTOS_URL)),
            ("Open Google Drive in browser", lambda: webbrowser.open(
                organiser.GOOGLE_DRIVE_URL)),
            ("Link a local Drive folder…", _link_folder),
            ("View linked photos", _view_linked)]:
        tk.Button(win, text=label, command=command,
                  bg=THEME["button_bg"], fg=THEME["text"],
                  activebackground=THEME["button_active"],
                  relief="flat", bd=1, padx=10, pady=6).pack(
            anchor="w", padx=12, pady=3)
    tk.Label(win, text="Google Photos: " + organiser.GOOGLE_PHOTOS_URL
             + "\nGoogle Drive: " + organiser.GOOGLE_DRIVE_URL,
             bg=THEME["bg"], fg=THEME["muted"],
             font=("TkDefaultFont", 9), justify="left").pack(
        anchor="w", padx=12, pady=(10, 0))
    return "Google Drive Photos — open in browser, or link a local Drive folder."


# ---------------------------------------------------------------------------
# GUI
# ---------------------------------------------------------------------------

class OrganiserApp:
    """Tkinter window. All work goes through run_cli() above."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.theme = THEME
        root.title("File Organiser")
        root.geometry("880x980")
        root.minsize(880, 800)
        root.configure(bg=THEME["bg"])
        # The pending action Apply would carry out, or None.
        # Only set after an Organise/Duplicates preview.
        self.pending_action: str | None = None
        self.pending_folder: str = ""
        self.pending_mode: str = "all"
        self.pending_days: int = 30

        # -- Friendly header (v1.7.0) ---------------------------------
        # A warm band at the top: the tool name, and one plain
        # line saying what it does for Neil. Stored on self so
        # the render tests can find it.
        header = tk.Frame(root, bg=THEME["header_bg"])
        header.pack(fill="x")
        self.header_frame = header
        self.header_label = tk.Label(
            header, text="File Organiser", font=("TkDefaultFont", 16, "bold"),
            bg=THEME["header_bg"], fg=THEME["header_fg"])
        self.header_label.pack(anchor="w", padx=16, pady=(10, 0))
        self.header_subtitle = tk.Label(
            header,
            text="Sort your photos and files, safely — preview first, "
                 "nothing moves until you say so.",
            font=("TkDefaultFont", 10),
            bg=THEME["header_bg"], fg=THEME["header_sub_fg"],
            wraplength=840, justify="left")
        self.header_subtitle.pack(anchor="w", padx=16, pady=(0, 10))

        # -- Folder row ------------------------------------------------
        folder_frame = tk.Frame(root, bg=THEME["bg"])
        folder_frame.pack(fill="x", padx=10, pady=(10, 5))
        tk.Label(folder_frame, text="Folder:", bg=THEME["bg"],
                 fg=THEME["text"], font=("TkDefaultFont", 10)).pack(side="left")
        self.folder_var = tk.StringVar(value=load_last_folder())
        self.folder_entry = tk.Entry(folder_frame, textvariable=self.folder_var)
        self.folder_entry.pack(side="left", fill="x", expand=True, padx=5)
        tk.Button(folder_frame, text="Browse…",
                  bg=THEME["button_bg"], fg=THEME["text"],
                  activebackground=THEME["button_active"],
                  relief="flat", bd=1, padx=10, pady=4,
                  command=self.browse_folder).pack(side="left")
        tk.Label(root, text=BUTTON_DESCRIPTIONS["Browse…"],
                 fg=THEME["muted"], bg=THEME["bg"],
                 font=("TkDefaultFont", 9)).pack(
            anchor="w", padx=10, pady=(0, 2))

        # -- Search row -------------------------------------------------
        search_frame = tk.LabelFrame(root, text="Search", bg=THEME["surface"],
                                     fg=THEME["heading"],
                                     font=("TkDefaultFont", 11, "bold"),
                                     padx=8, pady=6)
        search_frame.pack(fill="x", padx=10, pady=8)
        tk.Label(search_frame, text="Name contains:", bg=THEME["surface"],
                 fg=THEME["text"]).grid(
            row=0, column=0, sticky="w", padx=5, pady=5)
        self.search_var = tk.StringVar()
        tk.Entry(search_frame, textvariable=self.search_var, width=28).grid(
            row=0, column=1, padx=5, pady=5)
        tk.Label(search_frame, text="Extension:", bg=THEME["surface"],
                 fg=THEME["text"]).grid(
            row=0, column=2, sticky="w", padx=5, pady=5)
        self.ext_var = tk.StringVar()
        tk.Entry(search_frame, textvariable=self.ext_var, width=10).grid(
            row=0, column=3, padx=5, pady=5)
        tk.Button(search_frame, text="Search",
                  bg=THEME["button_bg"], fg=THEME["text"],
                  activebackground=THEME["button_active"],
                  relief="flat", bd=1, padx=10, pady=4,
                  command=self.on_search).grid(row=0, column=4, padx=5, pady=5)
        tk.Label(search_frame, text=BUTTON_DESCRIPTIONS["Search"],
                 fg=THEME["muted"], bg=THEME["surface"],
                 font=("TkDefaultFont", 9)).grid(
            row=1, column=0, columnspan=5, sticky="w", padx=5, pady=(0, 5))

        # -- Tag row ----------------------------------------------------
        tag_frame = tk.LabelFrame(root, text="Tag a file", bg=THEME["surface"],
                                  fg=THEME["heading"],
                                  font=("TkDefaultFont", 11, "bold"),
                                  padx=8, pady=6)
        tag_frame.pack(fill="x", padx=10, pady=8)
        tk.Label(tag_frame, text="File:", bg=THEME["surface"],
                 fg=THEME["text"]).grid(
            row=0, column=0, sticky="w", padx=5, pady=5)
        self.tag_file_var = tk.StringVar()
        tk.Entry(tag_frame, textvariable=self.tag_file_var, width=38).grid(
            row=0, column=1, padx=5, pady=5)
        tk.Button(tag_frame, text="Browse file…",
                  bg=THEME["button_bg"], fg=THEME["text"],
                  activebackground=THEME["button_active"],
                  relief="flat", bd=1, padx=10, pady=4,
                  command=self.browse_tag_file).grid(row=0, column=2, padx=5, pady=5)
        tk.Label(tag_frame, text="Tag(s):", bg=THEME["surface"],
                 fg=THEME["text"]).grid(
            row=1, column=0, sticky="w", padx=5, pady=5)
        self.tag_var = tk.StringVar()
        tk.Entry(tag_frame, textvariable=self.tag_var, width=28).grid(
            row=1, column=1, sticky="w", padx=5, pady=5)
        tk.Button(tag_frame, text="Add tag",
                  bg=THEME["button_bg"], fg=THEME["text"],
                  activebackground=THEME["button_active"],
                  relief="flat", bd=1, padx=10, pady=4,
                  command=self.on_add_tag).grid(row=1, column=2, padx=5, pady=5)
        tk.Button(tag_frame, text="Find tag",
                  bg=THEME["button_bg"], fg=THEME["text"],
                  activebackground=THEME["button_active"],
                  relief="flat", bd=1, padx=10, pady=4,
                  command=self.on_find_tag).grid(row=1, column=3, padx=5, pady=5)
        tk.Label(tag_frame,
                 text=BUTTON_DESCRIPTIONS["Browse file…"] + "  "
                 + BUTTON_DESCRIPTIONS["Add tag"] + "  "
                 + BUTTON_DESCRIPTIONS["Find tag"],
                 fg=THEME["muted"], bg=THEME["surface"],
                 font=("TkDefaultFont", 9)).grid(
            row=2, column=0, columnspan=4, sticky="w", padx=5, pady=(0, 5))

        # -- Action buttons, grouped with a short description --------
        # v1.5.0: every button sits in a labelled section with its
        # plain-English description underneath (BUTTON_DESCRIPTIONS).
        # No button was removed and no handler changed — only the
        # layout. "Apply" is still armed only after a preview.
        tidy = self._section(root, "Tidy up")
        self._action_cell(tidy, 0, 0, "Organise (preview)",
                          self.on_organise_preview)
        self._action_cell(tidy, 0, 1, "Duplicates",
                          self.on_duplicates_preview)
        self._action_cell(tidy, 0, 2, "Sort Downloads",
                          self.on_sort_preview)
        self._action_cell(tidy, 1, 0, "Rename (preview)",
                          self.on_rename_preview)
        self._action_cell(tidy, 1, 1, "Takeout (preview)",
                          self.on_takeout_preview)

        photos = self._section(root, "Photos")
        self._action_cell(photos, 0, 0, "Similar",
                          self.on_similar_preview)
        self._action_cell(photos, 0, 1, "Compare side-by-side",
                          self.on_compare)
        self._action_cell(photos, 0, 2, "Photo gallery",
                          self.on_gallery)
        self._action_cell(photos, 1, 0, "Google Drive Photos",
                          self.on_drive_photos)
        self._action_cell(photos, 1, 1, "Photo viewer",
                          self.on_viewer)

        find = self._section(root, "Find things")
        self._action_cell(find, 0, 0, "Report", self.on_report)
        self._action_cell(find, 0, 1, "Content search",
                          self.on_content_search)
        self._action_cell(find, 0, 2, "Export report",
                          self.on_export_report)
        self._action_cell(find, 1, 0, "What's changed",
                          self.on_changes)
        self._action_cell(find, 1, 1, "Schedule",
                          self.on_schedule)

        check = self._section(root, "Check the PC")
        self._action_cell(check, 0, 0, "Health check",
                          self.on_health)
        self._action_cell(check, 0, 1, "Broken shortcuts",
                          self.on_shortcuts_preview)
        self._action_cell(check, 0, 2, "Large files",
                          self.on_large)
        self._action_cell(check, 1, 0, "Empty folders",
                          self.on_empty)

        # -- Advanced — fixer & useful tools (v1.6.0) ---------------
        # Fixer first, then useful checks. Repair guide is the
        # "next step up" from Health check: it fixes what Health
        # check found. Windows system repairs are never run by
        # the tool — the last button opens a window with the
        # exact commands to copy and run yourself, as Admin.
        advanced = self._section(root, "Advanced — fixer & useful tools")
        self._action_cell(advanced, 0, 0, "Repair guide",
                          self.on_repair_preview)
        self._action_cell(advanced, 0, 1, "Zero-byte files",
                          self.on_zerobyte_preview)
        self._action_cell(advanced, 0, 2, "Long paths",
                          self.on_longpaths)
        self._action_cell(advanced, 1, 0, "Wrong dates",
                          self.on_dates_preview)
        self._action_cell(advanced, 1, 1, "Duplicate folders",
                          self.on_dupfolders)
        self._action_cell(advanced, 1, 2, "Backup manifest",
                          self.on_manifest)
        self._action_cell(advanced, 2, 0, "Windows repair commands",
                          self.on_repair_commands)

        finish = self._section(root, "Finish — apply, undo or clear")
        self.apply_button = self._action_cell(
            finish, 0, 0, "Apply", self.on_apply, state="disabled")
        self._action_cell(finish, 0, 1, "Undo (preview)",
                          self.on_undo_preview)
        self._action_cell(finish, 0, 2, "Clear",
                          self.clear_results)

        # -- Purge / retention -----------------------------------------
        # Kept as its own row because it needs the "days" box as
        # well as a button; its description is under the button,
        # and the safety note is underneath the row.
        purge_frame = self._section(root, "Clean up safely — purge")
        purge_row = tk.Frame(purge_frame, bg=THEME["surface"])
        purge_row.grid(row=0, column=0, columnspan=3, sticky="w",
                       padx=4, pady=4)
        tk.Label(purge_row, bg=THEME["surface"], fg=THEME["text"],
                 text="Purge quarantine older than:").pack(side="left", padx=2)
        self.purge_days_var = tk.StringVar(value="30")
        tk.Entry(purge_row, textvariable=self.purge_days_var,
                 width=5).pack(side="left", padx=2)
        tk.Label(purge_row, text="days", bg=THEME["surface"],
                 fg=THEME["text"]).pack(side="left", padx=2)
        tk.Button(purge_row, text="Purge (preview)",
                  bg=THEME["button_bg"], fg=THEME["text"],
                  activebackground=THEME["button_active"],
                  relief="flat", bd=1, padx=10, pady=4,
                  command=self.on_purge_preview).pack(side="left", padx=5)
        tk.Label(purge_frame,
                 text=BUTTON_DESCRIPTIONS["Purge (preview)"]
                 + " Only _similar/ and _duplicates/; nothing is "
                 "deleted until you press Apply and confirm.",
                 fg=THEME["muted"], bg=THEME["surface"],
                 font=("TkDefaultFont", 9),
                 wraplength=800, justify="left").grid(
            row=1, column=0, columnspan=3, sticky="w", padx=4, pady=(0, 4))

        # -- Results area -----------------------------------------------
        tk.Label(root, text="Preview / results:", bg=THEME["bg"],
                 fg=THEME["heading"],
                 font=("TkDefaultFont", 11, "bold")).pack(
            anchor="w", padx=10, pady=(5, 0))
        self.results = scrolledtext.ScrolledText(
            root, wrap="word", height=18, state="disabled",
            bg=THEME["results_bg"], fg=THEME["text"],
            font=("TkDefaultFont", 10))
        self.results.pack(fill="both", expand=True, padx=10, pady=5)

        # -- Status bar ---------------------------------------------------
        self.status_var = tk.StringVar(value="Ready — preview first, nothing moves until you press Apply.")
        tk.Label(root, textvariable=self.status_var, anchor="w",
                 bg=THEME["status_bg"], fg=THEME["text"],
                 font=("TkDefaultFont", 9),
                 relief="flat").pack(fill="x", padx=10, pady=(0, 10))

    # -- helpers ---------------------------------------------------------
    def _action_cell(self, parent, row: int, col: int, text: str,
                     command, state: str | None = None):
        """One button with its plain-English description underneath.

        The button text is the key into BUTTON_DESCRIPTIONS, so
        every action button gets exactly one short line under it.
        Handlers, preview-then-Apply rules and logic are unchanged
        — this only changes how the button looks. Returns the
        Button widget (callers keep it, e.g. the Apply button).
        v1.7.0: warm sand buttons with generous padding; the two
        primary actions (Organise / Apply) use the terracotta
        accent with white text, so the eye lands on them first.
        Descriptions are 9pt warm brown, never grey-on-grey.
        """
        cell = tk.Frame(parent, bg=THEME["surface"])
        cell.grid(row=row, column=col, padx=6, pady=6, sticky="nsew")
        if text in PRIMARY_BUTTONS:
            btn = tk.Button(cell, text=text, command=command, wraplength=200,
                            bg=THEME["accent"], fg=THEME["accent_fg"],
                            activebackground=THEME["accent_active"],
                            activeforeground=THEME["accent_fg"],
                            font=("TkDefaultFont", 10, "bold"),
                            relief="flat", bd=1, padx=8, pady=7)
        else:
            btn = tk.Button(cell, text=text, command=command, wraplength=200,
                            bg=THEME["button_bg"], fg=THEME["text"],
                            activebackground=THEME["button_active"],
                            relief="flat", bd=1, padx=8, pady=7)
        if state is not None:
            btn.config(state=state)
        btn.pack(fill="x")
        tk.Label(cell, text=BUTTON_DESCRIPTIONS[text], fg=THEME["muted"],
                 bg=THEME["surface"],
                 font=("TkDefaultFont", 9), wraplength=200,
                 justify="left").pack(fill="x", anchor="w", pady=(4, 0))
        return btn

    def _section(self, parent, title: str):
        """A labelled group of action buttons (3 columns).

        v1.7.0: soft-white card on the warm cream background,
        warm-brown bold heading, extra padding so sections
        breathe instead of crowding together.
        """
        frame = tk.LabelFrame(parent, text=title, bg=THEME["surface"],
                              fg=THEME["heading"],
                              font=("TkDefaultFont", 11, "bold"),
                              padx=8, pady=8)
        frame.pack(fill="x", padx=10, pady=8)
        for col in range(3):
            frame.columnconfigure(col, weight=1)
        return frame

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

    def on_gallery(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        try:
            status = open_gallery_window(self.root, folder)
        except tk.TclError:
            status = ("Photo gallery needs a display — use "
                      "`gallery` on the command line instead.")
        self.show(status + "\n", status)
        self.set_pending(None, "")

    def on_viewer(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        try:
            status = open_viewer_window(self.root, folder)
        except tk.TclError:
            status = ("Photo viewer needs a display — use "
                      "`viewer` on the command line instead.")
        self.show(status + "\n", status)
        self.set_pending(None, "")

    def on_drive_photos(self) -> None:
        """Google Drive Photos: linked folder -> gallery; else a
        window with the two options (open in browser / link a
        local Drive folder). Nothing is downloaded or moved."""
        try:
            status = drive_photos_status()
        except OSError:
            status = {"linked_folder": "", "exists": False,
                      "photo_count": 0,
                      "photos_url": organiser.GOOGLE_PHOTOS_URL,
                      "drive_url": organiser.GOOGLE_DRIVE_URL}
        if status["linked_folder"] and status["exists"]:
            folder = status["linked_folder"]
            try:
                gallery_status = open_gallery_window(self.root, folder)
            except tk.TclError:
                gallery_status = (
                    f"Google Drive photos folder: {folder} "
                    f"({status['photo_count']} photo(s)). The gallery "
                    "needs a display — use `gallery <folder>` on the "
                    "command line instead.")
            self.show(
                f"Google Drive photos folder: {folder}\n"
                + gallery_status + "\n"
                "Google Photos online: "
                f"{status['photos_url']}  |  Google Drive online: "
                f"{status['drive_url']}\n"
                "Use drive-photos --open, or the button in the "
                "Drive Photos window, to open them in your browser.",
                gallery_status)
            self.set_pending(None, "")
            return
        try:
            dialog_status = open_drive_photos_window(
                self.root, status["linked_folder"],
                self.folder_var.get())
        except tk.TclError:
            dialog_status = (
                "Google Drive Photos needs a display for its window. "
                "Open in your browser instead: "
                f"{organiser.GOOGLE_PHOTOS_URL} and "
                f"{organiser.GOOGLE_DRIVE_URL} — or link a local "
                "Drive folder with: "
                "drive-photos --link <folder>")
        self.show(dialog_status + "\n", dialog_status)
        self.set_pending(None, "")

    # -- Advanced handlers (v1.6.0) -------------------------------
    def on_repair_preview(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        _code, out = preview_repair(folder)
        self.show(out, "Repair preview — nothing fixed yet. Press Apply to do the safe fixes.")
        self.set_pending("repair", folder)

    def on_zerobyte_preview(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        _code, out = zerobyte_files(folder)
        self.show(out, "Zero-byte files listed — nothing moved. Press Apply to move them to _zero-byte/.")
        self.set_pending("zerobyte", folder)

    def on_longpaths(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        _code, out = longpaths_files(folder)
        self.show(out, "Long paths listed — read-only, nothing was renamed.")
        self.set_pending(None, "")

    def on_dates_preview(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        _code, out = wrong_dates(folder)
        self.show(out, "Wrong dates listed — nothing changed. Press Apply to fix the fixable ones.")
        self.set_pending("dates", folder)

    def on_dupfolders(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        _code, out = duplicate_folders(folder)
        self.show(out, "Duplicate folder names listed — read-only, nothing was moved or merged.")
        self.set_pending(None, "")

    def on_manifest(self) -> None:
        folder = self.need_folder()
        if folder is None:
            return
        out = filedialog.asksaveasfilename(
            title="Save backup manifest as",
            initialfile="organiser-manifest.json",
            defaultextension=".json",
            filetypes=[("JSON", "*.json")])
        if not out:
            return
        _code, result = export_manifest(folder, out)
        self.show(result, f"Backup manifest saved to {out}.")

    def on_repair_commands(self) -> None:
        """Open the Windows repair commands window.

        This only shows the exact commands, what each one does
        and what it needs, with a Copy button for each. Nothing
        is run from here — Neil runs the command himself, on
        purpose, from an Admin Command Prompt.
        """
        win = tk.Toplevel(self.root)
        win.title("Windows repair commands — copy and run yourself")
        win.geometry("760x520")
        win.configure(bg=THEME["bg"])
        tk.Label(win, text="These repairs need Admin rights and can "
                 "take 10-30 minutes. This tool never runs them — "
                 "copy one, paste it into an Admin Command Prompt, "
                 "and run it yourself.", wraplength=720,
                 bg=THEME["bg"], fg=THEME["text"],
                 justify="left").pack(padx=10, pady=(10, 5))
        status_var = tk.StringVar(value="Nothing copied yet.")
        for name, command, does, needs in organiser.REPAIR_GUIDE:
            frame = tk.LabelFrame(win, text=name, bg=THEME["surface"],
                                  fg=THEME["heading"],
                                  font=("TkDefaultFont", 11, "bold"))
            frame.pack(fill="x", padx=10, pady=4)
            tk.Label(frame, text=command, font=("TkFixedFont", 10),
                     bg=THEME["surface"], fg=THEME["text"],
                     anchor="w").pack(fill="x", padx=5, pady=(4, 0))
            tk.Label(frame, text=f"{does} {needs}", wraplength=700,
                     bg=THEME["surface"], fg=THEME["muted"],
                     font=("TkDefaultFont", 9),
                     justify="left").pack(
                fill="x", padx=5, pady=(0, 4))

            def _copy(cmd=command, label=name, var=status_var):
                self.root.clipboard_clear()
                self.root.clipboard_append(cmd)
                var.set(f"Copied: {label} — {cmd}")

            tk.Button(frame, text="Copy command",
                      bg=THEME["button_bg"], fg=THEME["text"],
                      activebackground=THEME["button_active"],
                      relief="flat", bd=1, padx=10, pady=4,
                      command=_copy).pack(anchor="e", padx=5, pady=(0, 5))
        tk.Label(win, textvariable=status_var, anchor="w",
                 bg=THEME["status_bg"], fg=THEME["text"],
                 relief="flat").pack(fill="x", padx=10, pady=10)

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
            "repair": ("Do the safe repairs shown in the preview?\n\n"
                       "Verified-empty folders are removed, broken "
                       "shortcuts move to _broken-shortcuts/, and old "
                       "installers move to _archive/ (never deleted). "
                       "No Windows system repair (sfc, DISM, chkdsk) "
                       "is run — those are listed for you to run "
                       "yourself, as Admin."),
            "zerobyte": ("Move the zero-byte files shown in the preview "
                         "to _zero-byte/?\n\nNothing is deleted, and "
                         "the move is logged so Undo can put them back. "
                         "Check the list first — some programs use a "
                         "0-byte file as a placeholder."),
            "dates": ("Set the modified date of the fixable files "
                      "shown in the preview to their taken date "
                      "(EXIF or filename)?\n\nOnly the file's date "
                      "changes — its contents are never touched. The "
                      "old dates are saved, and `dates --restore` "
                      "puts them back."),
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
            "repair": apply_repair,
            "zerobyte": apply_zerobyte,
            "dates": apply_dates,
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
