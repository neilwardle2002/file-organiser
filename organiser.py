#!/usr/bin/env python3
"""
file-organiser — a single multi-purpose command-line tool.

Organise photos by taken date, organise other files by type,
find exact duplicates, search files, tag files, and report
a summary of a folder.

Inspired by (newly written code, not copied from):
  Elodie, GooglePhotosTakeoutHelper, Czkawka, fclones,
  TagStudio, ripgrep, Files, Local-File-Organizer, llama-fs.
See README.md for credits.

Safety:
  * Dry-run / preview is the default for any move.
    Nothing is moved unless --apply is given.
  * Files are never deleted — except by `purge`, which only
    ever deletes files inside _similar/ and _duplicates/
    that are older than a chosen number of days, only with
    --apply, and never on a timer. Duplicates are moved to a
    _duplicates folder, never removed, until purged.
  * Hidden files and folders are skipped by default.
  * Symlinks are never followed.

Usage:
  python3 organiser.py organise <path> [--apply]
  python3 organiser.py duplicates <path> [--apply]
  python3 organiser.py similar <path> [--apply]
  python3 organiser.py search <path> [--name TEXT] [--ext .jpg]
                                     [--min-size SIZE] [--max-size SIZE]
                                     [--after YYYY-MM-DD] [--before YYYY-MM-DD]
  python3 organiser.py content <path> --text TEXT
  python3 organiser.py tag add <file> <tag> [...]
  python3 organiser.py tag remove <file> <tag> [...]
  python3 organiser.py tag list [--file FILE]
  python3 organiser.py tag find <tag>
  python3 organiser.py report <path> [--export FILE]
  python3 organiser.py empty <path> [--apply --remove-empty]
  python3 organiser.py large <path> [--min-size SIZE]
  python3 organiser.py sort <path> [--dest DIR] [--apply]
  python3 organiser.py rename <path> [--strip-copies] [--apply]
  python3 organiser.py undo <path> [--apply]
  python3 organiser.py compare <path> [--source similar|duplicates|both]
                                     [--keep FILE --move FILE ...] [--apply]
  python3 organiser.py purge <path> [--days N] [--apply]
  python3 organiser.py takeout <path> [--apply]
  python3 organiser.py changes <path> [--since DATE|LAST] [--update]
  python3 organiser.py schedule --add --folder <path> [--script-only]
  python3 organiser.py schedule --list
  python3 organiser.py schedule --remove
  python3 organiser.py health <path> [--export FILE]
  python3 organiser.py shortcuts <path> [--apply]

Run `python3 organiser.py --help` or
`python3 organiser.py <command> --help` for details.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

__version__ = "1.4.0"

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PHOTO_EXTS = {
    ".jpg", ".jpeg", ".png", ".heic", ".heif", ".tiff", ".tif",
    ".webp", ".gif", ".bmp", ".svg", ".raw", ".dng",
}

VIDEO_EXTS = {
    ".mp4", ".mov", ".avi", ".mkv", ".webm", ".wmv", ".m4v",
    ".mpg", ".mpeg", ".3gp",
}

# A Live Photo is a still (.heic/.jpg) plus a short .mov with the
# same stem in the same folder. Keep the pair together when
# organising: the .mov follows its still into Photos/YYYY/MM/.
LIVE_PHOTO_STILL_EXTS = {".heic", ".heif", ".jpg", ".jpeg"}

INSTALLER_EXTS = {
    ".exe", ".msi", ".dmg", ".pkg", ".deb", ".rpm", ".apk",
    ".appimage", ".msix",
}

# Extensions that are (usually) plain text, for content search.
TEXT_EXTS = {
    ".txt", ".md", ".csv", ".log", ".json", ".xml", ".html", ".htm",
    ".py", ".js", ".ts", ".css", ".ini", ".cfg", ".conf", ".yaml",
    ".yml", ".toml", ".srt", ".bat", ".ps1", ".sh",
}

UNDO_LOG_NAME = ".organiser-moves.json"
# The undo log is a JSON list of {"time", "src", "dest", "kind"}.
# One log lives in each organised folder, next to the tags file.

PURGE_LOG_NAME = ".organiser-purged.json"
# The purge log is a JSON list of {"time", "path", "size_bytes",
# "moved_time", "basis", "folder"} — a permanent record of files
# permanently deleted by `purge`. It is never itself purged.

SNAPSHOT_NAME = ".organiser-snapshot.json"
# The snapshot is a JSON object {"created", "root", "total_files",
# "total_size_bytes", "files": {relpath: {"size_bytes", "mtime",
# "md5"}}} written by `changes` on its first run, and diffed
# against on later runs. It lives in the folder it describes.
# Files over SNAPSHOT_HASH_LIMIT are listed with "md5": null
# (same 100 MB limit as sync_bridge): they can still be reported
# as new/deleted, but cannot be recognised as moved.
SNAPSHOT_HASH_LIMIT = 100 * 1024 * 1024

# Tool state files that never belong in a snapshot (or a takeout
# sort): the snapshot itself, the undo/purge logs, the tags store,
# and the report file the weekly schedule writes.
WEEKLY_REPORT_NAME = "organiser-weekly-report.json"

# Weekly preview schedule (see `schedule`): the scheduled job
# only ever runs `report --export ...` — preview only, never
# --apply, never moves or deletes anything.
SCHEDULE_TASK_NAME = "File Organiser weekly preview"
SCHEDULE_MARKER = "file-organiser weekly preview"
# Cron / schtasks weekday names. Cron uses 0 for Sunday.
SCHEDULE_WEEKDAYS = {"MON": 1, "TUE": 2, "WED": 3, "THU": 4,
                     "FRI": 5, "SAT": 6, "SUN": 0}
DEFAULT_SCHEDULE_DAY = "SUN"
DEFAULT_SCHEDULE_TIME = "09:00"

# Health-check thresholds (see `health`): a drive is WARN when
# free space is below 15% of the drive or below 15 GB, and FAIL
# when it is below 10% or below 10 GB. Either condition alone is
# enough — a nearly-full small drive and a large drive with only
# a few GB left are both warnings.
HEALTH_WARN_FREE_FRAC = 0.15
HEALTH_WARN_FREE_BYTES = 15 * 1024 ** 3
HEALTH_FAIL_FREE_FRAC = 0.10
HEALTH_FAIL_FREE_BYTES = 10 * 1024 ** 3

# Windows health checks this tool points at but never runs
# itself (they need Admin rights, a reboot, or 10-30 minutes,
# and one of them can change system files — so the user runs
# them, on purpose, from their own Admin prompt).
WINDOWS_HEALTH_CHECKS = [
    ("SMART / drive health",
     "CrystalDiskInfo (free, needs Admin) — check each drive's "
     "SMART status, temperature and health. The tool does not "
     "read SMART itself; no Python SMART library is required."),
    ("System files", "sfc /scannow  (Admin Command Prompt)"),
    ("Windows image", "DISM /Online /Cleanup-Image /RestoreHealth  "
     "(Admin, 10-30 min) — only if sfc reports problems it cannot fix"),
    ("Memory", "Windows Memory Diagnostic (mdsched) — needs a reboot, "
     "5-10 min"),
    ("Stability", "Reliability Monitor / Event Viewer — recent "
     "crashes and driver errors"),
]

# Folder broken shortcuts are moved to (never deleted).
BROKEN_SHORTCUTS_DIR = "_broken-shortcuts"

# Quarantine / holding folders. Files moved here by duplicates /
# similar / compare are NOT deleted — they wait here until the
# user explicitly purges them (see `purge`), or undoes the move.
HOLDING_DIRS = {"_similar", "_duplicates"}

TYPE_FOLDERS = {
    "Documents": {
        ".pdf", ".doc", ".docx", ".txt", ".md", ".rtf", ".odt",
        ".xls", ".xlsx", ".ppt", ".pptx", ".csv", ".epub", ".pages",
    },
    "Images": PHOTO_EXTS,
    "Videos": VIDEO_EXTS,
    "Audio": {
        ".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".wma",
    },
    "Archives": {
        ".zip", ".tar", ".gz", ".rar", ".7z", ".bz2", ".xz", ".tgz",
    },
}

# Reverse lookup: extension -> folder name. Photos are handled
# separately by organise (they go to Photos/YYYY/MM), so Images
# here is only a fallback for the type map.
EXT_TO_FOLDER = {}
for _folder, _exts in TYPE_FOLDERS.items():
    for _ext in _exts:
        EXT_TO_FOLDER[_ext] = _folder

# Folders the tool itself creates / manages — never organise them
# as if they were ordinary content.
MANAGED_DIRS = {"_duplicates", "_similar", "Photos", "Documents", "Images",
                "Videos", "Audio", "Archives", "Other"}

DEFAULT_TAGS_FILE = ".organiser-tags.json"

SNAPSHOT_EXCLUDE = {SNAPSHOT_NAME, UNDO_LOG_NAME, PURGE_LOG_NAME,
                    DEFAULT_TAGS_FILE, WEEKLY_REPORT_NAME}

# Sort-Downloads categories, mirroring Neil's PC/laptop tidy
# (see custom skill pc_organisation): Music; Games; Work Files
# for Luceco (EV docs); Tai Chi/Qigong learning; Books for
# Calibre; Films; Apps/Installers; Family Records and Pics.
# Rules are checked in priority order in plan_sort_downloads().
SORT_MUSIC_EXTS = {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".wma"}
SORT_BOOK_EXTS = {".epub", ".mobi", ".azw", ".azw3", ".cbz", ".cbr"}
SORT_GAME_ARCHIVE_EXTS = {".zip", ".rar", ".7z", ".tar", ".gz"}
GAME_KEYWORDS = ("game", "repack", "fitgirl", "gog", "steam", "mod",
                 "minecraft", "save", "dlc")
LEARNING_KEYWORDS = ("tai chi", "taichi", "qigong", "qi gong", "lesson",
                     "course", "tutorial", "learn")

# YYYY-MM-DD, YYYY_MM_DD, YYYYMMDD, and YYYY-MM-DD at the start
# of a filename such as "2015-10-13 10.44.02.mp4".
FILENAME_DATE_RE = re.compile(
    r"(20\d{2}|19\d{2})[-_.]?(\d{2})[-_.]?(\d{2})"
)

SIZE_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*([kmgt]?b?)?$", re.IGNORECASE)
SIZE_MULTIPLIERS = {"": 1, "b": 1, "k": 1024, "kb": 1024,
                    "m": 1024 ** 2, "mb": 1024 ** 2,
                    "g": 1024 ** 3, "gb": 1024 ** 3,
                    "t": 1024 ** 4, "tb": 1024 ** 4}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def human_size(n: int) -> str:
    """Format a byte count, e.g. 1536 -> '1.5 KB'."""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{n} B"
        n /= 1024
    return f"{n} B"


def parse_size(text: str) -> int:
    """Parse '1024', '10KB', '2.5 MB' etc. into bytes."""
    m = SIZE_RE.match(text.strip())
    if not m:
        raise argparse.ArgumentTypeError(
            f"cannot parse size {text!r} — use e.g. 1024, 10KB, 2.5MB")
    value, suffix = m.groups()
    return int(float(value) * SIZE_MULTIPLIERS[(suffix or "").lower()])


def parse_date(text: str) -> date:
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"cannot parse date {text!r} — use YYYY-MM-DD")


def md5_of(path: Path, chunk: int = 1024 * 1024) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        while True:
            data = f.read(chunk)
            if not data:
                break
            h.update(data)
    return h.hexdigest()


def is_hidden(path: Path) -> bool:
    return any(part.startswith(".") for part in path.parts)


def walk_files(root: Path, include_hidden: bool = False):
    """Yield regular files under root, without following symlinks.

    Symlinked files and directories are skipped (never followed),
    as are hidden files/directories unless --include-hidden is set.
    The tool's own tags file is skipped.
    """
    skipped_symlinks = 0
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        # os.walk with followlinks=False still lists symlinked dirs
        # in dirnames; prune them (and hidden dirs) so we never
        # descend into them.
        # Prune symlinked and (by default) hidden directories so we
        # never descend into them. Managed folders (Photos, Documents,
        # _duplicates, ...) are *not* pruned here — a report/search
        # should still see files already organised into them.
        # organise/duplicates handle "already in place" themselves.
        dirnames[:] = [
            d for d in dirnames
            if not os.path.islink(Path(dirpath) / d)
            and (include_hidden or not d.startswith("."))
        ]
        for name in filenames:
            p = Path(dirpath) / name
            if os.path.islink(p):
                skipped_symlinks += 1
                continue
            if not include_hidden and name.startswith("."):
                continue
            if name == DEFAULT_TAGS_FILE:
                continue
            if p.is_file():
                yield p
    if skipped_symlinks:
        print(f"Note: skipped {skipped_symlinks} symlinked file(s).",
              file=sys.stderr)


def unique_dest(dest: Path) -> Path:
    """If dest exists, return dest with a (1), (2), ... suffix."""
    if not dest.exists():
        return dest
    stem, suffix = dest.stem, dest.suffix
    i = 1
    while True:
        candidate = dest.with_name(f"{stem} ({i}){suffix}")
        if not candidate.exists():
            return candidate
        i += 1


# ---------------------------------------------------------------------------
# Undo log — every applied move is recorded, so it can be reversed
# ---------------------------------------------------------------------------

def undo_log_path(root: Path) -> Path:
    return root / UNDO_LOG_NAME


def load_undo_log(log_file: Path) -> list:
    if not log_file.exists():
        return []
    try:
        data = json.loads(log_file.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def append_undo_log(log_file: Path, moves) -> None:
    """Append (src, dest, kind) moves to the undo log.

    moves is an iterable of (src_path, dest_path, kind). Paths are
    stored as strings. The log is only written for applied moves,
    never for a dry-run preview.
    """
    entries = load_undo_log(log_file)
    now = datetime.now().isoformat(timespec="seconds")
    for src, dest, kind in moves:
        entries.append({"time": now, "src": str(src),
                        "dest": str(dest), "kind": kind})
    log_file.parent.mkdir(parents=True, exist_ok=True)
    log_file.write_text(json.dumps(entries, indent=2),
                        encoding="utf-8")


def apply_moves(plans, root: Path, log_kind: str = "move"):
    """Move every (src, dest, kind) in plans; return (moved, skipped, done).

    done is the list of (src, dest, kind) that actually moved, in
    order — suitable for the undo log and for tag updates. Files
    are never deleted; a destination that already holds an
    identical copy is skipped, and a different file at the
    destination gets a (1), (2), ... suffix instead of being
    overwritten.
    """
    moved, skipped, done = 0, 0, []
    for src, dest, kind in plans:
        try:
            dest = unique_dest(dest)
            if dest.exists() and md5_of(src) == md5_of(dest):
                print(f"  skip (identical copy already there): {src.name}")
                skipped += 1
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
            done.append((src, dest, kind))
            moved += 1
        except OSError as e:
            print(f"  ERROR moving {src}: {e}", file=sys.stderr)
            skipped += 1
    return moved, skipped, done


# ---------------------------------------------------------------------------
# Tags — v1.1: tags follow the file when it moves
# ---------------------------------------------------------------------------

def _tags_value(entry):
    """Normalise one tags-store value to a list of tags."""
    if isinstance(entry, list):
        return sorted({str(t).lower() for t in entry})
    if isinstance(entry, dict):
        return sorted({str(t).lower() for t in entry.get("tags", [])})
    return []


def update_tags_for_moves(store: Path, moves) -> int:
    """Move tag entries from old paths to new paths after a move.

    This is the fix for the v1.0 bug where tags were keyed by
    absolute path and a moved file kept its old path in the
    store. Returns how many entries were updated. If the store
    does not exist, or no moved file was tagged, returns 0.
    """
    if not moves or not store.exists():
        return 0
    data = load_tags(store)
    if not data:
        return 0
    updated = 0
    for src, dest, _kind in moves:
        old_key = str(Path(src).resolve())
        # Also try the un-resolved string, for stores written
        # before paths were normalised.
        for key in (old_key, str(src)):
            if key in data:
                tags = _tags_value(data.pop(key))
                new_key = str(Path(dest).resolve())
                data[new_key] = sorted(set(data.get(new_key, []) if isinstance(data.get(new_key), list) else _tags_value(data.get(new_key, []))) | set(tags))
                updated += 1
                break
    if updated:
        save_tags(store, data)
    return updated


def repair_stale_tag_paths(store: Path) -> int:
    """Fix tag entries whose file is no longer at the stored path.

    If a file with the same name is found under the store's
    folder (the usual case after an organise move), the entry
    is re-pointed at the file's current location. Returns how
    many entries were repaired. Entries with no matching file
    anywhere under the folder are left alone and reported as
    stale by tag find/list, not silently dropped.
    """
    if not store.exists():
        return 0
    data = load_tags(store)
    if not data:
        return 0
    base = store.parent
    repaired = 0
    for key in list(data):
        p = Path(key)
        if p.exists():
            continue
        # Same filename somewhere under the store's folder?
        matches = [q for q in base.rglob(p.name)
                   if q.is_file() and not q.is_symlink()]
        if len(matches) == 1:
            data[str(matches[0].resolve())] = data.pop(key)
            repaired += 1
    if repaired:
        save_tags(store, data)
    return repaired


# ---------------------------------------------------------------------------
# Photo dates
# ---------------------------------------------------------------------------

def _exif_datetime_pillow(path: Path):
    """DateTimeOriginal via Pillow, if Pillow is installed."""
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        with Image.open(path) as img:
            exif = img.getexif()
            if not exif:
                return None
            # 36867 = DateTimeOriginal, 306 = DateTime
            for tag in (36867, 306):
                raw = exif.get(tag)
                if raw:
                    return _parse_exif_datetime(str(raw))
    except Exception:
        return None
    return None


def _parse_exif_datetime(raw: str):
    """'2020:12:29 15:34:16' -> date(2020, 12, 29), else None."""
    try:
        return datetime.strptime(raw.strip(), "%Y:%m:%d %H:%M:%S").date()
    except ValueError:
        return None


def _exif_datetime_stdlib(path: Path):
    """Minimal stdlib JPEG EXIF reader (DateTimeOriginal, tag 0x9003).

    Only used when Pillow is not available. Returns a date or None.
    Handles the common JPEG APP1 / TIFF layout; anything unusual
    simply returns None instead of raising.
    """
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        return None
    # Find the Exif APP1 segment.
    idx = data.find(b"Exif\x00\x00")
    if idx < 0:
        return None
    tiff = data[idx + 6:]
    if len(tiff) < 8:
        return None
    endian = "<" if tiff[:2] == b"II" else ">" if tiff[:2] == b"MM" else None
    if endian is None or struct.unpack(endian + "H", tiff[2:4])[0] != 42:
        return None

    def read_ifd(offset):
        count = struct.unpack(endian + "H", tiff[offset:offset + 2])[0]
        entries = {}
        for i in range(count):
            e = offset + 2 + i * 12
            if e + 12 > len(tiff):
                break
            tag, typ, num = struct.unpack(endian + "HHI", tiff[e:e + 8])
            val = tiff[e + 8:e + 12]
            entries[tag] = (typ, num, val)
        return entries

    def ascii_value(entry):
        typ, num, val = entry
        if typ != 2:  # ASCII
            return None
        if num <= 4:
            raw = val[:num]
        else:
            off = struct.unpack(endian + "I", val)[0]
            raw = tiff[off:off + num]
        return raw.rstrip(b"\x00").decode("ascii", errors="ignore")

    try:
        ifd0_off = struct.unpack(endian + "I", tiff[4:8])[0]
        ifd0 = read_ifd(ifd0_off)
        # Some writers (including Pillow) put DateTimeOriginal
        # directly in IFD0; others put it in the Exif sub-IFD
        # pointed to by tag 0x8769. Check both.
        ifds = [ifd0]
        exif_ptr = ifd0.get(0x8769)
        if exif_ptr:
            exif_off = struct.unpack(endian + "I", exif_ptr[2])[0]
            ifds.append(read_ifd(exif_off))
        for ifd in ifds:
            for tag in (0x9003, 0x9004, 0x0132):
                # DateTimeOriginal, DateTimeDigitized, DateTime
                entry = ifd.get(tag)
                if entry:
                    raw = ascii_value(entry)
                    if raw:
                        parsed = _parse_exif_datetime(raw)
                        if parsed:
                            return parsed
    except (struct.error, IndexError, ValueError):
        return None
    return None


def filename_date(name: str):
    """A YYYY-MM-DD / YYYYMMDD date embedded in a filename, or None."""
    m = FILENAME_DATE_RE.search(name)
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def photo_date(path: Path):
    """Return (taken_date, source) for a photo.

    source is one of 'exif', 'filename', 'modified'.
    'modified' means no taken date was found — the file's
    modification date is used as a last resort, and the photo
    counts as "undated" in reports.
    """
    taken = _exif_datetime_pillow(path) or _exif_datetime_stdlib(path)
    if taken:
        return taken, "exif"
    taken = filename_date(path.name)
    if taken:
        return taken, "filename"
    mtime = datetime.fromtimestamp(path.stat().st_mtime).date()
    return mtime, "modified"


def is_photo(path: Path) -> bool:
    return path.suffix.lower() in PHOTO_EXTS


def is_video(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_EXTS


def video_date(path: Path):
    """Return (taken_date, source) for a video, same logic as photos.

    Videos rarely carry EXIF, so in practice this is the date in
    the filename, else the modified date (counted as "undated").
    """
    taken = filename_date(path.name)
    if taken:
        return taken, "filename"
    mtime = datetime.fromtimestamp(path.stat().st_mtime).date()
    return mtime, "modified"


def is_live_photo_still(path: Path) -> bool:
    return path.suffix.lower() in LIVE_PHOTO_STILL_EXTS


# ---------------------------------------------------------------------------
# Google Photos Takeout — JSON sidecars carry the real taken date
# ---------------------------------------------------------------------------

# Takeout names a sidecar after its media file: IMG_1234.jpg.json.
# Quirks, all handled by takeout_sidecar_candidates():
#   * numbered copies: IMG_1234(1).jpg may have IMG_1234.jpg(1).json
#     (the (1) goes after the media extension, before .json);
#   * edited copies: IMG_1234-edited.jpg usually has no sidecar of
#     its own — the date lives in IMG_1234.jpg.json;
#   * " (1)" copies: IMG_1234 (1).jpg -> IMG_1234.jpg.json.
_EDITED_RE = re.compile(r"-edited$", re.IGNORECASE)
_COPY_PAREN_RE = re.compile(r"\((\d+)\)$")
_COPY_SPACE_RE = re.compile(r" \(\d+\)$")


def takeout_sidecar_candidates(path: Path) -> list:
    """JSON sidecar paths to try for a Takeout media file, in order."""
    name, stem, suffix = path.name, path.stem, path.suffix
    cands = [path.with_name(name + ".json")]
    m = _COPY_PAREN_RE.search(stem)
    if m:
        base = stem[:m.start()]
        cands.append(path.with_name(f"{base}{suffix}({m.group(1)}).json"))
    if _EDITED_RE.search(stem):
        base = _EDITED_RE.sub("", stem)
        cands.append(path.with_name(f"{base}{suffix}.json"))
    m2 = _COPY_SPACE_RE.search(stem)
    if m2:
        base = stem[:m2.start()]
        cands.append(path.with_name(f"{base}{suffix}.json"))
    # De-duplicate, keeping order.
    seen, out = set(), []
    for c in cands:
        if str(c) not in seen:
            seen.add(str(c))
            out.append(c)
    return out


def takeout_json_date(sidecar: Path):
    """The taken date from one Takeout JSON sidecar, or None.

    Uses photoTakenTime.timestamp first, then creationTime.timestamp
    (both Unix seconds, usually strings). A missing key, a bad
    timestamp or an unreadable file all return None — the caller
    then falls back to EXIF / filename / modified date, exactly as
    `organise` does. The sidecar is never modified or moved.
    """
    try:
        data = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    for key in ("photoTakenTime", "creationTime"):
        block = data.get(key)
        if isinstance(block, dict):
            try:
                return datetime.fromtimestamp(int(block.get("timestamp"))).date()
            except (TypeError, ValueError, OverflowError, OSError):
                continue
    return None


def takeout_date(path: Path):
    """Return (taken_date, source) for a Takeout photo.

    source is 'takeout-json' when a sidecar supplied the date,
    else 'exif' / 'filename' / 'modified' exactly as photo_date().
    Google strips the taken date from the file itself on export,
    so the sidecar is checked first.
    """
    for sidecar in takeout_sidecar_candidates(path):
        if sidecar.is_file():
            taken = takeout_json_date(sidecar)
            if taken:
                return taken, "takeout-json"
    return photo_date(path)


def takeout_video_date(path: Path):
    """Return (taken_date, source) for a Takeout video.

    Same as takeout_date(), but the fallback is video_date()
    (filename date, else modified date).
    """
    for sidecar in takeout_sidecar_candidates(path):
        if sidecar.is_file():
            taken = takeout_json_date(sidecar)
            if taken:
                return taken, "takeout-json"
    return video_date(path)


# ---------------------------------------------------------------------------
# organise
# ---------------------------------------------------------------------------

def plan_organise(root: Path, mode: str, include_hidden: bool,
                  takeout: bool = False):
    """Return a list of (source, destination, kind) planned moves.

    Photos go to Photos/YYYY/MM/ by taken date; videos go to
    Videos/YYYY/MM/ by the same date logic (filename date, else
    modified date); other files go to their type folder. A Live
    Photo's .mov travels with its still into the same
    Photos/YYYY/MM/ folder.

    With takeout=True (the `takeout` command), dates come from the
    Google Photos Takeout JSON sidecars first (see takeout_date),
    and the sidecar .json files themselves — plus Takeout's
    archive_browser.html index — are left in place, never moved.
    """
    plans = []
    planned_srcs = set()
    # Live Photo pairs first: a .mov sharing a still's stem in the
    # same folder travels with the still, not to Videos/.
    all_files = list(walk_files(root, include_hidden=include_hidden))
    live_mov = set()
    for f in all_files:
        if is_live_photo_still(f) and f.with_suffix(".mov").is_file():
            live_mov.add(f.with_suffix(".mov"))
    for src in all_files:
        # Never move the tool itself, and never re-organise files
        # already moved to _duplicates/ by the duplicates command.
        if src.name in ("organiser.py", UNDO_LOG_NAME):
            continue
        if takeout and (src.suffix.lower() == ".json"
                        or src.name == "archive_browser.html"):
            # Takeout metadata, not media: the .json sidecars carry
            # the taken dates (read, never moved), and
            # archive_browser.html is Takeout's index page.
            continue
        if "_duplicates" in src.relative_to(root).parts:
            continue
        if "_similar" in src.relative_to(root).parts:
            continue
        ext = src.suffix.lower()
        if mode in ("all", "photos") and is_photo(src):
            taken, _source = (takeout_date(src) if takeout
                              else photo_date(src))
            dest_dir = root / "Photos" / f"{taken.year:04d}" / f"{taken.month:02d}"
            dest = dest_dir / src.name
            if src.parent != dest_dir:
                plans.append((src, dest, "photo"))
                planned_srcs.add(src)
            # Live Photo: a .mov with the same stem travels with it.
            if is_live_photo_still(src):
                mov = src.with_suffix(".mov")
                if mov.is_file() and mov not in planned_srcs:
                    mov_dest = dest_dir / mov.name
                    if mov.parent != dest_dir:
                        plans.append((mov, mov_dest, "live-photo"))
                        planned_srcs.add(mov)
        elif mode in ("all", "files", "videos") and is_video(src):
            if src in live_mov and mode in ("all", "photos"):
                continue  # travels with its still, planned above
            taken, _source = (takeout_video_date(src) if takeout
                              else video_date(src))
            dest_dir = root / "Videos" / f"{taken.year:04d}" / f"{taken.month:02d}"
            dest = dest_dir / src.name
            if src.parent == dest_dir:
                continue
            plans.append((src, dest, "video"))
        elif mode in ("all", "files") and not is_photo(src) and not is_video(src):
            folder = EXT_TO_FOLDER.get(ext, "Other")
            dest_dir = root / folder
            dest = dest_dir / src.name
            if src.parent == dest_dir:
                continue
            # Don't re-move files already sitting in a managed folder
            # of the right type.
            if src.parent.name == folder and src.parent.parent == root:
                continue
            plans.append((src, dest, "file"))
    return plans


def cmd_organise(args) -> int:
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"Error: {root} is not a directory.", file=sys.stderr)
        return 2
    plans = plan_organise(root, args.mode, args.include_hidden)
    if not plans:
        print(f"Nothing to organise in {root} — everything is already in place.")
        return 0

    by_kind = Counter(kind for _, _, kind in plans)
    print(f"Planned moves in {root}: {len(plans)} "
          f"({by_kind.get('photo', 0)} photos, "
          f"{by_kind.get('video', 0)} videos, "
          f"{by_kind.get('live-photo', 0)} live-photo videos, "
          f"{by_kind.get('file', 0)} files)")
    for src, dest, kind in plans:
        print(f"  {kind}: {src.relative_to(root)} -> {dest.relative_to(root)}")

    if not args.apply:
        print("\nDry-run only — nothing was moved. "
              "Re-run with --apply to move the files.")
        return 0

    moved, skipped, done = apply_moves(plans, root)
    if done:
        append_undo_log(undo_log_path(root), done)
        updated = update_tags_for_moves(root / DEFAULT_TAGS_FILE, done)
        if updated:
            print(f"Updated {updated} tag entr{'y' if updated == 1 else 'ies'} "
                  f"to the files' new locations.")
        print(f"Moves logged to {UNDO_LOG_NAME} — "
              f"run `undo {root}` to reverse them.")
    print(f"\nMoved {moved} file(s), skipped {skipped}.")
    return 0


# ---------------------------------------------------------------------------
# takeout — sort a Google Photos Takeout export by taken date
# ---------------------------------------------------------------------------

def cmd_takeout(args) -> int:
    """Sort a Google Photos Takeout export into Photos/YYYY/MM/.

    Same destinations as `organise`, but the taken date comes
    from the Takeout JSON sidecars first (photoTakenTime), because
    Google strips the date from the exported files themselves.
    Sidecar .json files and archive_browser.html are left in
    place. Dry-run by default; --apply moves the media files and
    logs the moves for undo. Nothing is ever deleted.
    """
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"Error: {root} is not a directory.", file=sys.stderr)
        return 2
    plans = plan_organise(root, args.mode, args.include_hidden,
                          takeout=True)
    if not plans:
        print(f"Nothing to sort in this Takeout export in {root} — "
              f"everything is already in place.")
        return 0

    # How many planned files got their date from a JSON sidecar?
    # (Re-checking the date here is cheap: sidecars are tiny JSON.)
    json_dated = 0
    for src, _dest, kind in plans:
        if kind == "video":
            _taken, source = takeout_video_date(src)
        elif kind == "photo":
            _taken, source = takeout_date(src)
        else:
            # "live-photo" .mov files travel with their still and
            # take the still's date, so they are not counted here.
            continue
        if source == "takeout-json":
            json_dated += 1

    by_kind = Counter(kind for _, _, kind in plans)
    print(f"Planned Takeout moves in {root}: {len(plans)} "
          f"({by_kind.get('photo', 0)} photos, "
          f"{by_kind.get('video', 0)} videos, "
          f"{by_kind.get('live-photo', 0)} live-photo videos, "
          f"{by_kind.get('file', 0)} other files)")
    print(f"  {json_dated} file(s) dated from their Takeout JSON "
          f"sidecar; the rest use EXIF / filename / modified date, "
          f"as `organise` does.")
    print("  JSON sidecars and archive_browser.html are left in place.")
    for src, dest, kind in plans:
        print(f"  {kind}: {src.relative_to(root)} -> {dest.relative_to(root)}")

    if not args.apply:
        print("\nDry-run only — nothing was moved. "
              "Re-run with --apply to sort the export.")
        return 0

    moved, skipped, done = apply_moves(plans, root)
    if done:
        append_undo_log(undo_log_path(root), done)
        updated = update_tags_for_moves(root / DEFAULT_TAGS_FILE, done)
        if updated:
            print(f"Updated {updated} tag entr{'y' if updated == 1 else 'ies'} "
                  f"to the files' new locations.")
        print(f"Moves logged to {UNDO_LOG_NAME} — "
              f"run `undo {root}` to reverse them.")
    print(f"\nMoved {moved} file(s), skipped {skipped}. "
          f"JSON sidecars were left in place.")
    return 0


# ---------------------------------------------------------------------------
# duplicates
# ---------------------------------------------------------------------------

def find_duplicate_groups(root: Path, min_size: int, include_hidden: bool):
    """Group files by (size, MD5); return groups with 2+ members."""
    by_size = defaultdict(list)
    for p in walk_files(root, include_hidden=include_hidden):
        # Don't treat the holding folders as a source of new groups.
        if "_duplicates" in p.parts or "_similar" in p.parts:
            continue
        try:
            size = p.stat().st_size
        except OSError:
            continue
        if size >= min_size:
            by_size[size].append(p)

    groups = []
    for size, paths in by_size.items():
        if len(paths) < 2:
            continue
        by_hash = defaultdict(list)
        for p in paths:
            try:
                by_hash[md5_of(p)].append(p)
            except OSError:
                continue
        for h, members in by_hash.items():
            if len(members) > 1:
                # Keep the earliest-modified copy; move the rest.
                members.sort(key=lambda p: (p.stat().st_mtime, str(p)))
                groups.append({"hash": h, "size": size, "members": members})
    # Biggest waste first.
    groups.sort(key=lambda g: g["size"] * (len(g["members"]) - 1), reverse=True)
    return groups


def cmd_duplicates(args) -> int:
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"Error: {root} is not a directory.", file=sys.stderr)
        return 2
    groups = find_duplicate_groups(root, args.min_size, args.include_hidden)
    if not groups:
        print(f"No exact duplicates found in {root}.")
        return 0

    total_extra = sum(g["size"] * (len(g["members"]) - 1) for g in groups)
    print(f"Found {len(groups)} duplicate group(s) in {root}, "
          f"{human_size(total_extra)} in extra copies.")
    for i, g in enumerate(groups, 1):
        print(f"\nGroup {i}: {g['size']} bytes each, "
              f"MD5 {g['hash'][:12]}…, {len(g['members'])} copies")
        for j, m in enumerate(g["members"]):
            keep = " (keep)" if j == 0 else " (extra)"
            print(f"  {m.relative_to(root)}{keep}")

    if not args.apply:
        print("\nDry-run only — nothing was moved. "
              "Re-run with --apply to move extra copies to _duplicates/.")
        return 0

    dest_dir = root / "_duplicates"
    dest_dir.mkdir(parents=True, exist_ok=True)
    plans = [(extra, dest_dir / extra.name, "duplicate")
             for g in groups for extra in g["members"][1:]]
    moved, skipped, done = apply_moves(plans, root)
    if done:
        append_undo_log(undo_log_path(root), done)
        updated = update_tags_for_moves(root / DEFAULT_TAGS_FILE, done)
        if updated:
            print(f"Updated {updated} tag entr{'y' if updated == 1 else 'ies'} "
                  f"to the files' new locations.")
    print(f"\nMoved {moved} extra copy/copies to {dest_dir}. "
          f"Nothing was deleted.")
    return 0


# ---------------------------------------------------------------------------
# search
# ---------------------------------------------------------------------------

def cmd_search(args) -> int:
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"Error: {root} is not a directory.", file=sys.stderr)
        return 2
    needle = args.name.lower() if args.name else None
    ext = args.ext.lower() if args.ext else None
    if ext and not ext.startswith("."):
        ext = "." + ext

    results = []
    for p in walk_files(root, include_hidden=args.include_hidden):
        if needle and needle not in p.name.lower():
            continue
        if ext and p.suffix.lower() != ext:
            continue
        try:
            st = p.stat()
        except OSError:
            continue
        if args.min_size is not None and st.st_size < args.min_size:
            continue
        if args.max_size is not None and st.st_size > args.max_size:
            continue
        mtime = datetime.fromtimestamp(st.st_mtime).date()
        if args.after and mtime < args.after:
            continue
        if args.before and mtime > args.before:
            continue
        if getattr(args, "contains", None):
            try:
                if st.st_size > 1024 * 1024:
                    continue
                text = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if args.contains.lower() not in text.lower():
                continue
        results.append((p, st.st_size, mtime))

    results.sort(key=lambda r: str(r[0]))
    if args.limit:
        results = results[:args.limit]
    if not results:
        print("No files matched.")
        return 0
    print(f"{len(results)} file(s) matched in {root}:")
    for p, size, mtime in results:
        print(f"  {human_size(size):>10}  {mtime}  {p.relative_to(root)}")
    return 0


# ---------------------------------------------------------------------------
# tag
# ---------------------------------------------------------------------------

def load_tags(tags_file: Path) -> dict:
    if not tags_file.exists():
        return {}
    try:
        data = json.loads(tags_file.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {}
        # Normalise values to plain tag lists (v1.0 stored lists;
        # a dict value {"tags": [...], "md5": ...} is also accepted).
        return {k: _tags_value(v) for k, v in data.items()}
    except (OSError, json.JSONDecodeError) as e:
        print(f"Warning: could not read tags file {tags_file}: {e}",
              file=sys.stderr)
        return {}


def save_tags(tags_file: Path, data: dict) -> None:
    tags_file.parent.mkdir(parents=True, exist_ok=True)
    tags_file.write_text(json.dumps(data, indent=2, sort_keys=True),
                         encoding="utf-8")


def tags_path(args) -> Path:
    if args.tags_file:
        return Path(args.tags_file).resolve()
    return (Path.cwd() / DEFAULT_TAGS_FILE).resolve()


def cmd_tag(args) -> int:
    store = tags_path(args)
    data = load_tags(store)

    if args.tag_cmd == "add":
        key = str(Path(args.file).resolve())
        tags = sorted(set(data.get(key, [])) | {t.lower() for t in args.tags})
        data[key] = tags
        save_tags(store, data)
        print(f"Tagged {args.file} with: {', '.join(tags)}")
        print(f"(stored in {store})")
        return 0

    if args.tag_cmd == "remove":
        key = str(Path(args.file).resolve())
        existing = set(data.get(key, []))
        removed = sorted(existing & {t.lower() for t in args.tags})
        data[key] = sorted(existing - set(removed))
        if not data[key]:
            del data[key]
        save_tags(store, data)
        print(f"Removed from {args.file}: {', '.join(removed) or '(none)'}")
        return 0

    if args.tag_cmd == "list":
        repaired = repair_stale_tag_paths(store)
        if repaired:
            data = load_tags(store)
            print(f"(Re-pointed {repaired} tag entr{'y' if repaired == 1 else 'ies'} "
                  f"to the files' current locations.)")
        if args.file:
            key = str(Path(args.file).resolve())
            print(f"{args.file}: {', '.join(data.get(key, [])) or '(no tags)'}")
        else:
            if not data:
                print("No tags stored.")
            for key in sorted(data):
                stale = "" if Path(key).exists() else "  [file not at this path]"
                print(f"{key}: {', '.join(data[key])}{stale}")
        return 0

    if args.tag_cmd == "find":
        repaired = repair_stale_tag_paths(store)
        if repaired:
            data = load_tags(store)
            print(f"(Re-pointed {repaired} tag entr{'y' if repaired == 1 else 'ies'} "
                  f"to the files' current locations.)")
        want = args.tag.lower()
        matches = [k for k, tags in data.items() if want in tags]
        if not matches:
            print(f"No files tagged '{args.tag}'.")
            return 0
        print(f"{len(matches)} file(s) tagged '{args.tag}':")
        for m in sorted(matches):
            stale = "" if Path(m).exists() else "  [file not at this path]"
            print(f"  {m}{stale}")
        return 0

    print("Error: tag needs a subcommand (add / remove / list / find).",
          file=sys.stderr)
    return 2


# ---------------------------------------------------------------------------
# similar photos — heuristic, never deletes, preview by default
# ---------------------------------------------------------------------------

def _jpeg_dimensions(path: Path):
    """(width, height) of a JPEG from its SOF marker, stdlib only."""
    try:
        data = path.read_bytes()
    except OSError:
        return None
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2):
            h = struct.unpack(">H", data[i + 5:i + 7])[0]
            w = struct.unpack(">H", data[i + 7:i + 9])[0]
            return (w, h)
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        length = struct.unpack(">H", data[i + 2:i + 4])[0]
        i += 2 + length
    return None


def _png_dimensions(path: Path):
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", data[16:24])
        return (w, h)
    return None


def image_brightness(path: Path):
    """Return (mean_brightness 0-255, stddev) for an image, or None.

    With Pillow installed this is a real pixel measurement (mean
    and spread of the greyscale values). Without Pillow it falls
    back to a crude file-level heuristic and returns None, so
    dark/blank detection is simply skipped — never guessed.
    """
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        with Image.open(path) as img:
            grey = img.convert("L")
            grey.thumbnail((64, 64))
            px = list(grey.getdata())
    except Exception:
        return None
    if not px:
        return None
    mean = sum(px) / len(px)
    var = sum((v - mean) ** 2 for v in px) / len(px)
    return mean, var ** 0.5


def find_similar_groups(root: Path, within_seconds: int = 2,
                        include_hidden: bool = False):
    """Group photos that are probably near-duplicates.

    Returns a list of groups, each {"reason": ..., "members": [...]}:
    * "same-time": two or more photos whose taken/modified time
      is within `within_seconds` and whose sizes are within 20%
      of each other (burst / repeated shots).
    * "dark": mean brightness < 12 (near-black shots).
    * "blank": brightness spread (stddev) < 5 (uniform grey/black/
      red frames, e.g. pocket shots) — Pillow only.
    * "tiny": a photo under 2 KB that is also under 100x100 px
      where dimensions could be read (likely a thumbnail, not a
      real photo) — stdlib dimensions only.
    This is a heuristic, not an exact test: groups are for
    review, and --apply only moves flagged files to _similar/,
    never deletes them.
    """
    photos = [p for p in walk_files(root, include_hidden=include_hidden)
              if is_photo(p) and "_duplicates" not in p.parts
              and "_similar" not in p.parts]
    groups = []

    # Same-time groups: same date+time window, similar size.
    timed = []
    for p in photos:
        try:
            taken, _src = photo_date(p)
            # photo_date only gives a date; use mtime for seconds.
            ts = p.stat().st_mtime
            timed.append((ts, p))
        except OSError:
            continue
    timed.sort()
    current = []
    for ts, p in timed:
        if current and ts - current[-1][0] <= within_seconds:
            current.append((ts, p))
        else:
            if len(current) > 1:
                members = [q for _, q in current]
                sizes = [q.stat().st_size for q in members]
                if sizes and max(sizes) <= max(1, min(sizes)) * 1.2:
                    groups.append({"reason": "same-time",
                                   "members": members})
            current = [(ts, p)]
    if len(current) > 1:
        members = [q for _, q in current]
        sizes = [q.stat().st_size for q in members]
        if sizes and max(sizes) <= max(1, min(sizes)) * 1.2:
            groups.append({"reason": "same-time", "members": members})

    # Dark / blank / tiny, per file.
    for p in photos:
        stats = image_brightness(p)
        if stats is not None:
            mean, std = stats
            if mean < 12:
                groups.append({"reason": "dark", "members": [p]})
            elif std < 5:
                groups.append({"reason": "blank", "members": [p]})
        try:
            size = p.stat().st_size
        except OSError:
            continue
        if size < 2048:
            dims = _jpeg_dimensions(p) or _png_dimensions(p)
            if dims and dims[0] < 100 and dims[1] < 100:
                groups.append({"reason": "tiny", "members": [p]})
    return groups


def cmd_similar(args) -> int:
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"Error: {root} is not a directory.", file=sys.stderr)
        return 2
    groups = find_similar_groups(root, args.within_seconds,
                                 args.include_hidden)
    if not groups:
        print(f"No similar / dark / blank photos found in {root}.")
        return 0
    total = sum(len(g["members"]) for g in groups)
    print(f"Found {len(groups)} similar-photo group(s) in {root} "
          f"({total} file(s)). Heuristic only — check before applying.")
    for i, g in enumerate(groups, 1):
        print(f"\nGroup {i} [{g['reason']}]:")
        for m in g["members"]:
            try:
                print(f"  {human_size(m.stat().st_size):>10}  "
                      f"{m.relative_to(root)}")
            except OSError:
                print(f"  {m.relative_to(root)}")
    if not args.apply:
        print("\nDry-run only — nothing was moved. Re-run with --apply "
              "to move flagged files to _similar/ (never deleted).")
        return 0
    dest_dir = root / "_similar"
    dest_dir.mkdir(parents=True, exist_ok=True)
    # Keep the first member of each same-time group; move the rest.
    # Dark/blank/tiny singletons are moved as flagged.
    plans = []
    for g in groups:
        members = g["members"]
        extras = members[1:] if g["reason"] == "same-time" else members
        for extra in extras:
            plans.append((extra, dest_dir / extra.name, "similar"))
    moved, skipped, done = apply_moves(plans, root)
    if done:
        append_undo_log(undo_log_path(root), done)
        update_tags_for_moves(root / DEFAULT_TAGS_FILE, done)
    print(f"\nMoved {moved} file(s) to {dest_dir}, skipped {skipped}. "
          f"Nothing was deleted.")
    return 0


# ---------------------------------------------------------------------------
# empty folders / large files / old installers
# ---------------------------------------------------------------------------

def find_empty_dirs(root: Path, include_hidden: bool = False):
    """Return directories under root that contain no files at all.

    A folder counts as empty only by file count (never by a
    rounded size): it must have no files in itself or in any
    subfolder. The root itself is never listed.
    """
    empties = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        d = Path(dirpath)
        if d == root:
            continue
        if not include_hidden and any(part.startswith(".")
                                      for part in d.relative_to(root).parts):
            continue
        # Any file anywhere under here?
        has_file = False
        for _dp, _dn, fn in os.walk(d, followlinks=False):
            if fn:
                has_file = True
                break
        if not has_file:
            empties.append(d)
    # Only list the outermost empty folders (a parent of an empty
    # folder is empty too — listing both is noise).
    outermost = []
    for d in sorted(empties):
        if not any(d != other and d.is_relative_to(other)
                   for other in empties):
            outermost.append(d)
    return outermost


def cmd_empty(args) -> int:
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"Error: {root} is not a directory.", file=sys.stderr)
        return 2
    empties = find_empty_dirs(root, args.include_hidden)
    if not empties:
        print(f"No empty folders found in {root}.")
        return 0
    print(f"Found {len(empties)} empty folder(s) in {root} "
          f"(0 files in each, checked by file count):")
    for d in empties:
        print(f"  {d.relative_to(root)}")
    if not args.apply or not args.remove_empty:
        print("\nDry-run only — nothing was removed. To remove these "
              "verified-empty folders, re-run with "
              "--apply --remove-empty.")
        return 0
    removed, skipped = 0, 0
    for d in empties:
        # Re-verify at removal time: still no files, still a dir.
        try:
            if any(d.rglob("*")):
                # rglob yields entries; a folder with only empty
                # subfolders still counts — check for files only.
                if any(p.is_file() for p in d.rglob("*")):
                    print(f"  skip (no longer empty): {d}", file=sys.stderr)
                    skipped += 1
                    continue
            shutil.rmtree(d)
            removed += 1
        except OSError as e:
            print(f"  ERROR removing {d}: {e}", file=sys.stderr)
            skipped += 1
    print(f"\nRemoved {removed} empty folder(s), skipped {skipped}. "
          f"Only verified-empty folders are ever removed.")
    return 0


def find_large_files(root: Path, min_size: int, include_hidden: bool):
    files = []
    for p in walk_files(root, include_hidden=include_hidden):
        try:
            size = p.stat().st_size
        except OSError:
            continue
        if size >= min_size:
            files.append((size, p))
    files.sort(reverse=True)
    return files


def find_old_installers(root: Path, older_days: int,
                        include_hidden: bool):
    """Installer files (.exe/.msi/...) older than older_days."""
    cutoff = datetime.now().timestamp() - older_days * 86400
    found = []
    for p in walk_files(root, include_hidden=include_hidden):
        if p.suffix.lower() not in INSTALLER_EXTS:
            continue
        try:
            if p.stat().st_mtime < cutoff:
                found.append(p)
        except OSError:
            continue
    found.sort(key=lambda p: str(p))
    return found


def cmd_large(args) -> int:
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"Error: {root} is not a directory.", file=sys.stderr)
        return 2
    large = find_large_files(root, args.min_size, args.include_hidden)
    print(f"Files of {human_size(args.min_size)} or more in {root}: "
          f"{len(large)}")
    for size, p in large[:args.top]:
        print(f"  {human_size(size):>10}  {p.relative_to(root)}")
    if args.installers:
        old = find_old_installers(root, args.older_than,
                                  args.include_hidden)
        print(f"\nInstaller files older than {args.older_than} days: "
              f"{len(old)}")
        for p in old:
            try:
                size = p.stat().st_size
                mtime = datetime.fromtimestamp(
                    p.stat().st_mtime).date()
                print(f"  {human_size(size):>10}  {mtime}  "
                      f"{p.relative_to(root)}")
            except OSError:
                print(f"  {p.relative_to(root)}")
    return 0



# ---------------------------------------------------------------------------
# health — disk space, biggest folders, uptime, Windows check pointers
# ---------------------------------------------------------------------------

def drive_status(free_bytes: int, total_bytes: int) -> str:
    """PASS / WARN / FAIL for one drive, from its free space.

    WARN below 15% free or below 15 GB free; FAIL below 10% free
    or below 10 GB free. Either condition alone is enough.
    """
    if total_bytes <= 0:
        return "FAIL"
    free_frac = free_bytes / total_bytes
    if (free_frac < HEALTH_FAIL_FREE_FRAC
            or free_bytes < HEALTH_FAIL_FREE_BYTES):
        return "FAIL"
    if (free_frac < HEALTH_WARN_FREE_FRAC
            or free_bytes < HEALTH_WARN_FREE_BYTES):
        return "WARN"
    return "PASS"


def drive_candidates(root: Path) -> list:
    """Drive / mount roots to check disk space for.

    Windows: every drive letter that exists (C:, D:, E:, ...),
    plus the folder's own drive. Linux/mac: the folder's mount
    point, plus every mount listed in /proc/mounts that exists.
    Results are de-duplicated (same device, same path) and sorted.
    """
    candidates = {str(root.anchor) if root.anchor else "/"}
    if os.name == "nt":
        import string
        for letter in string.ascii_uppercase:
            drive = f"{letter}:\\"
            if Path(drive).exists():
                candidates.add(drive)
    else:
        # /proc/mounts lists mount points; include each one that
        # exists, so a separate /home or /media drive is checked
        # too. Lines are "device mountpoint fstype options ...";
        # spaces in a mount point are written as \040.
        try:
            for line in Path("/proc/mounts").read_text(
                    encoding="utf-8", errors="ignore").splitlines():
                parts = line.split()
                if len(parts) >= 2:
                    mount = parts[1].replace("\\040", " ")
                    if Path(mount).exists():
                        candidates.add(mount)
        except OSError:
            pass
        candidates.add("/")
    # De-duplicate by device where possible, keeping the shortest
    # path for each device ("/" wins over a bind mount of it).
    by_device = {}
    for cand in sorted(candidates, key=len):
        try:
            dev = os.stat(cand).st_dev
        except OSError:
            continue
        by_device.setdefault(dev, cand)
    return sorted(by_device.values())


def system_uptime_seconds():
    """Seconds since the machine booted, or None if unknowable.

    Linux: /proc/uptime. Windows: GetTickCount64 via ctypes
    (milliseconds since boot). Anything else: None — the health
    report says "unknown" rather than guessing.
    """
    try:
        if Path("/proc/uptime").exists():
            return float(Path("/proc/uptime").read_text(
                encoding="utf-8").split()[0])
    except (OSError, ValueError, IndexError):
        pass
    if os.name == "nt":
        try:
            import ctypes
            return ctypes.windll.kernel32.GetTickCount64() / 1000.0
        except Exception:
            return None
    return None


def format_uptime(seconds) -> str:
    if seconds is None:
        return "unknown"
    seconds = int(seconds)
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60
    if days:
        return f"{days}d {hours}h {minutes}m"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def find_biggest_folders(root: Path, top: int = 10,
                         include_hidden: bool = False) -> list:
    """Top-level folders under root, by total size, biggest first.

    Returns [{"path", "size_bytes", "size", "files"}]. Loose files
    sitting directly in root are grouped as "(top level)". Files
    are counted with walk_files(), so symlinks and (by default)
    hidden files are excluded, exactly as in `report`.
    """
    totals = {}
    for p in walk_files(root, include_hidden=include_hidden):
        try:
            size = p.stat().st_size
        except OSError:
            continue
        rel = p.relative_to(root)
        key = rel.parts[0] if len(rel.parts) > 1 else "(top level)"
        entry = totals.setdefault(key, {"size_bytes": 0, "files": 0})
        entry["size_bytes"] += size
        entry["files"] += 1
    out = [{"path": name, "size_bytes": v["size_bytes"],
            "size": human_size(v["size_bytes"]), "files": v["files"]}
           for name, v in totals.items()]
    out.sort(key=lambda d: d["size_bytes"], reverse=True)
    return out[:top]


def build_health_data(root: Path, include_hidden: bool = False,
                      top: int = 10) -> dict:
    """Collect health-check data as a dict (also used for --export).

    Disk space per drive, biggest folders, largest files, old
    installers, empty-folder count, totals and uptime. SMART is
    deliberately NOT read here — see WINDOWS_HEALTH_CHECKS: the
    report points at CrystalDiskInfo instead. Nothing is run,
    moved or deleted by a health check; it only reads.
    """
    drives = []
    for cand in drive_candidates(root):
        try:
            total, used, free = shutil.disk_usage(cand)
        except OSError:
            continue
        drives.append({
            "drive": cand,
            "total_bytes": total, "total": human_size(total),
            "used_bytes": used, "used": human_size(used),
            "free_bytes": free, "free": human_size(free),
            "free_percent": round(100 * free / total, 1) if total else 0,
            "status": drive_status(free, total),
        })
    files = list(walk_files(root, include_hidden=include_hidden))
    total_size = 0
    largest = []
    for p in files:
        try:
            size = p.stat().st_size
        except OSError:
            continue
        total_size += size
        largest.append((size, str(p.relative_to(root))))
    largest.sort(key=lambda r: r[0], reverse=True)
    empties = find_empty_dirs(root, include_hidden)
    installers = find_old_installers(root, 180, include_hidden)
    uptime = system_uptime_seconds()
    if any(d["status"] == "FAIL" for d in drives):
        overall = "FAIL"
    elif any(d["status"] == "WARN" for d in drives):
        overall = "WARN"
    else:
        overall = "PASS"
    return {
        "root": str(root),
        "overall_status": overall,
        "drives": drives,
        "total_files": len(files),
        "total_size_bytes": total_size,
        "total_size": human_size(total_size),
        "biggest_folders": find_biggest_folders(root, top, include_hidden),
        "largest_files": [{"size_bytes": s, "size": human_size(s),
                           "path": p} for s, p in largest[:top]],
        "empty_folders": len(empties),
        "empty_folder_list": [str(d.relative_to(root)) for d in empties],
        "old_installers_180d_plus": [str(p.relative_to(root))
                                     for p in installers],
        "uptime_seconds": uptime,
        "uptime": format_uptime(uptime),
        "windows_checks": [{"name": name, "how": how}
                           for name, how in WINDOWS_HEALTH_CHECKS],
    }


def cmd_health(args) -> int:
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"Error: {root} is not a directory.", file=sys.stderr)
        return 2
    data = build_health_data(root, args.include_hidden, args.top)
    print(f"Health check for {root} — overall: {data['overall_status']}")
    print("  Disk space (WARN below 15% free or below 15 GB; "
          "FAIL below 10% free or below 10 GB):")
    if not data["drives"]:
        print("    (no drives could be checked)")
    for d in data["drives"]:
        print(f"    [{d['status']:4}] {d['drive']} — {d['free']} free "
              f"of {d['total']} ({d['free_percent']}% free)")
    print(f"  Folder: {data['total_files']} files, "
          f"{data['total_size']} in total")
    print(f"  Uptime: {data['uptime']}")
    print(f"  Biggest folders (top {min(args.top, len(data['biggest_folders']))}):")
    for f in data["biggest_folders"]:
        print(f"    {f['size']:>10}  {f['files']:>6} file(s)  {f['path']}")
    print(f"  Largest files (top {min(args.top, len(data['largest_files']))}):")
    for item in data["largest_files"]:
        print(f"    {item['size']:>10}  {item['path']}")
    print(f"  Empty folders: {data['empty_folders']} — see `empty`")
    print(f"  Old installers (180d+): {len(data['old_installers_180d_plus'])}")
    for p in data["old_installers_180d_plus"][:args.top]:
        print(f"    {p}")
    print("  Checks this tool does NOT run itself — run these yourself:")
    for c in data["windows_checks"]:
        print(f"    {c['name']}: {c['how']}")
    if args.export:
        out = Path(args.export)
        if args.format == "json" or out.suffix.lower() == ".json":
            out.write_text(json.dumps(data, indent=2), encoding="utf-8")
        else:
            lines = [f"Health check for {root} — overall: "
                     f"{data['overall_status']}"]
            for d in data["drives"]:
                lines.append(f"[{d['status']}] {d['drive']} — "
                             f"{d['free']} free of {d['total']} "
                             f"({d['free_percent']}% free)")
            lines.append(f"Folder: {data['total_files']} files, "
                         f"{data['total_size']}")
            lines.append(f"Uptime: {data['uptime']}")
            lines.append(f"Empty folders: {data['empty_folders']}")
            lines.append(f"Old installers (180d+): "
                         f"{len(data['old_installers_180d_plus'])}")
            for c in data["windows_checks"]:
                lines.append(f"{c['name']}: {c['how']}")
            out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\nHealth check exported to {out}")
    return 0


# ---------------------------------------------------------------------------
# shortcuts — find Windows .lnk / .url shortcuts whose target is gone
# ---------------------------------------------------------------------------

def parse_lnk_target(path: Path):
    """The target of a Windows .lnk file, or None if unparseable.

    Stdlib only, best effort: reads the Shell Link header
    (76 bytes, LinkFlags at offset 20), skips the LinkTargetIDList
    when present, then reads the LinkInfo block — the Unicode
    LocalBasePath when the header is long enough, else the ANSI
    one. Environment variables (%USERPROFILE%, ...) are expanded.
    Returns None when the file is not a Shell Link, has no
    LinkInfo, or has no usable base path — the caller reports
    that as "unknown target" rather than guessing.
    """
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if len(data) < 76 or data[:4] != b"\x4c\x00\x00\x00":
        return None
    flags = struct.unpack("<I", data[20:24])[0]
    offset = 76
    if flags & 0x01:  # HasLinkTargetIDList
        if offset + 2 > len(data):
            return None
        id_size = struct.unpack("<H", data[offset:offset + 2])[0]
        offset += 2 + id_size
    if not (flags & 0x02):  # HasLinkInfo
        return None
    if offset + 28 > len(data):
        return None
    info_size = struct.unpack("<I", data[offset:offset + 4])[0]
    header_size = struct.unpack("<I", data[offset + 4:offset + 8])[0]
    if info_size < 28 or offset + info_size > len(data):
        return None
    base = data[offset:offset + info_size]

    def _ansi(off):
        if off <= 0 or off >= len(base):
            return None
        end = base.find(b"\x00", off)
        raw = base[off:end if end >= 0 else len(base)]
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            text = raw.decode("mbcs", errors="ignore")
        return text or None

    def _unicode(off):
        if off <= 0 or off + 2 > len(base):
            return None
        # The terminator is a UTF-16 NUL (00 00) on a 2-byte
        # boundary from `off`. Searching for b"\x00\x00" anywhere
        # is wrong: the trailing \x00 of the last character plus
        # the first \x00 of the terminator looks like one, and
        # would chop the last character off ("real.txt" -> "real.tx").
        end = None
        i = off
        while i + 1 < len(base):
            if base[i] == 0 and base[i + 1] == 0:
                end = i
                break
            i += 2
        raw = base[off:end if end is not None else len(base)]
        if len(raw) % 2:
            raw = raw[:-1]
        try:
            text = raw.decode("utf-16-le", errors="strict")
        except UnicodeDecodeError:
            return None
        return text or None

    target = None
    if header_size >= 36:
        uni_off = struct.unpack("<I", base[28:32])[0]
        target = _unicode(uni_off)
    if not target:
        ansi_off = struct.unpack("<I", base[16:20])[0]
        target = _ansi(ansi_off)
    if not target:
        return None
    return os.path.expandvars(target)


def parse_url_target(path: Path):
    """The URL in a .url file ([InternetShortcut] URL=...), or None."""
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    for line in text.splitlines():
        line = line.strip()
        if line.lower().startswith("url="):
            return line[4:].strip() or None
    return None


def find_shortcuts(root: Path, include_hidden: bool = False) -> list:
    """Shortcuts under root, each with its target and status.

    Returns [{"path", "kind", "target", "status"}] where kind is
    "lnk" or "url" and status is one of:
    * "ok" — the target exists (a .lnk target is resolved
      relative to the shortcut's folder when it is relative);
    * "broken" — a .lnk target that no longer exists;
    * "unknown" — a .lnk whose target could not be parsed, or a
      .url with no URL= line;
    * "web" — a .url pointing at a web address (not a file, so
      it cannot be "broken" as a file link — it is listed, not
      moved).
    Shortcuts already moved to _broken-shortcuts/ (and the
    _duplicates/ / _similar/ holding folders) are skipped, so a
    second run does not re-report files already moved aside.
    """
    found = []
    for p in walk_files(root, include_hidden=include_hidden):
        rel_parts = p.relative_to(root).parts
        if rel_parts[0] in (BROKEN_SHORTCUTS_DIR, "_duplicates", "_similar"):
            continue
        ext = p.suffix.lower()
        if ext == ".lnk":
            target = parse_lnk_target(p)
            if target is None:
                found.append({"path": p, "kind": "lnk", "target": None,
                              "status": "unknown"})
                continue
            target_path = Path(target)
            if not target_path.is_absolute():
                target_path = (p.parent / target_path)
            status = "ok" if target_path.exists() else "broken"
            found.append({"path": p, "kind": "lnk", "target": target,
                          "status": status})
        elif ext == ".url":
            target = parse_url_target(p)
            if target is None:
                found.append({"path": p, "kind": "url", "target": None,
                              "status": "unknown"})
            elif target.lower().startswith(("http://", "https://",
                                            "ftp://", "file://")):
                found.append({"path": p, "kind": "url", "target": target,
                              "status": "web"})
            else:
                target_path = Path(target)
                if not target_path.is_absolute():
                    target_path = p.parent / target_path
                status = "ok" if target_path.exists() else "broken"
                found.append({"path": p, "kind": "url", "target": target,
                              "status": status})
    found.sort(key=lambda d: str(d["path"]))
    return found


def cmd_shortcuts(args) -> int:
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"Error: {root} is not a directory.", file=sys.stderr)
        return 2
    found = find_shortcuts(root, args.include_hidden)
    by_status = Counter(d["status"] for d in found)
    broken = [d for d in found if d["status"] == "broken"]
    print(f"Shortcuts in {root}: {len(found)} "
          f"({by_status.get('ok', 0)} working, "
          f"{len(broken)} broken, "
          f"{by_status.get('unknown', 0)} unknown target, "
          f"{by_status.get('web', 0)} web links)")
    if not found:
        print("No .lnk or .url shortcuts found.")
        return 0
    for d in found:
        target = d["target"] or "(target could not be read)"
        print(f"  [{d['status']:7}] {d['path'].relative_to(root)} -> {target}")
    if not broken:
        print("\nNo broken shortcuts — nothing to move.")
        return 0
    if not args.apply:
        print(f"\nDry-run only — nothing was moved. Re-run with --apply "
              f"to move the {len(broken)} broken shortcut(s) to "
              f"{BROKEN_SHORTCUTS_DIR}/ (never deleted). Unknown-target "
              f"shortcuts are listed, not moved — check them by hand.")
        return 0
    dest_dir = root / BROKEN_SHORTCUTS_DIR
    dest_dir.mkdir(parents=True, exist_ok=True)
    plans = [(d["path"], dest_dir / d["path"].name, "broken-shortcut")
             for d in broken]
    moved, skipped, done = apply_moves(plans, root)
    if done:
        append_undo_log(undo_log_path(root), done)
        update_tags_for_moves(root / DEFAULT_TAGS_FILE, done)
        print(f"Moves logged to {UNDO_LOG_NAME} — "
              f"run `undo {root}` to restore them.")
    print(f"\nMoved {moved} broken shortcut(s) to {dest_dir}, "
          f"skipped {skipped}. Nothing was deleted.")
    return 0


# ---------------------------------------------------------------------------
# sort — sort a Downloads-style folder in one go (PC tidy categories)
# ---------------------------------------------------------------------------

def sort_destination(name: str, ext: str, size: int, mtime: float):
    """Return the category folder (relative) for one file, or None.

    Priority order matters: EV docs and Tai Chi/Qigong are checked
    before generic type folders, and Films before generic Videos.
    """
    low = name.lower()
    # Work Files for Luceco — EV docs first.
    if "ev" in low and ext in (".pdf", ".doc", ".docx", ".txt", ".xls",
                               ".xlsx", ".ppt", ".pptx"):
        return Path("Work Files for Luceco") / "EV Docs"
    if any(k in low for k in LEARNING_KEYWORDS):
        return Path("Learning") / "Tai Chi and Qigong"
    if ext in SORT_MUSIC_EXTS:
        return Path("Music")
    if ext in (".sav", ".save") or "save" in low:
        return Path("Games") / "Saves"
    if ext in SORT_GAME_ARCHIVE_EXTS and any(k in low for k in GAME_KEYWORDS):
        return Path("Games") / "Game Archives"
    if ext in (".iso",):
        return Path("Games") / "Game Archives"
    if ext in VIDEO_EXTS:
        return Path("Films")
    if ext in SORT_BOOK_EXTS:
        return Path("books")
    if ext in INSTALLER_EXTS:
        return Path("Archive - Apps & Installers") / "Installers"
    if ext in (".pdf", ".doc", ".docx") and any(
            k in low for k in ("lesson", "course", "tutorial")):
        return Path("Learning")
    if ext in PHOTO_EXTS:
        return Path("Pictures")
    return None


def plan_sort(root: Path, dest_root: Path, include_hidden: bool):
    """Plan sorting loose files in root into category folders."""
    plans = []
    for src in walk_files(root, include_hidden=include_hidden):
        # Only loose files at the top level are sorted; files
        # already inside a category folder, and whole subfolders
        # (e.g. a book folder, which must stay intact for Calibre),
        # are left alone.
        rel = src.relative_to(root)
        if len(rel.parts) != 1:
            continue
        if src.name in ("organiser.py", UNDO_LOG_NAME, DEFAULT_TAGS_FILE):
            continue
        dest_rel = sort_destination(src.name, src.suffix.lower(),
                                    src.stat().st_size,
                                    src.stat().st_mtime)
        if dest_rel is None:
            # Fall back to the generic type folders.
            folder = EXT_TO_FOLDER.get(src.suffix.lower(), "Other")
            dest_rel = Path(folder)
        dest = dest_root / dest_rel / src.name
        plans.append((src, dest, "sort"))
    return plans


def cmd_sort(args) -> int:
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"Error: {root} is not a directory.", file=sys.stderr)
        return 2
    dest_root = Path(args.dest).resolve() if args.dest else root
    dest_root.mkdir(parents=True, exist_ok=True)
    plans = plan_sort(root, dest_root, args.include_hidden)
    if not plans:
        print(f"Nothing to sort in {root} — no loose files found.")
        return 0
    print(f"Planned sort moves in {root} -> {dest_root}: {len(plans)}")
    for src, dest, _kind in plans:
        print(f"  {src.name} -> {dest.relative_to(dest_root)}")
    if not args.apply:
        print("\nDry-run only — nothing was moved. "
              "Re-run with --apply to sort the files.")
        return 0
    moved, skipped, done = apply_moves(plans, root)
    if done:
        append_undo_log(undo_log_path(root), done)
        update_tags_for_moves(root / DEFAULT_TAGS_FILE, done)
        print(f"Moves logged to {UNDO_LOG_NAME} — "
              f"run `undo {root}` to reverse them.")
    print(f"\nSorted {moved} file(s), skipped {skipped}.")
    return 0


# ---------------------------------------------------------------------------
# rename — bulk rename, preview first
# ---------------------------------------------------------------------------

COPY_RE = re.compile(r"\s*\(\d+\)\s*$")
COPY_WORD_RE = re.compile(r"\s+-\s*copy\s*$", re.IGNORECASE)
COPY_WORD2_RE = re.compile(r"\s+copy\s*$", re.IGNORECASE)


def clean_name(name: str, strip_copies: bool, replacements):
    stem, suffix = Path(name).stem, Path(name).suffix
    new = stem
    if strip_copies:
        new = COPY_RE.sub("", new)
        new = COPY_WORD_RE.sub("", new)
        new = COPY_WORD2_RE.sub("", new)
    for old, new_text in replacements:
        new = new.replace(old, new_text)
    # Collapse repeated spaces / underscores, trim ends.
    new = re.sub(r"[ _]{2,}", " ", new).strip(" ._-")
    return new + suffix if new else name


def plan_rename(root: Path, strip_copies: bool, replacements,
                include_hidden: bool):
    plans = []
    for src in walk_files(root, include_hidden=include_hidden):
        if src.name in ("organiser.py", UNDO_LOG_NAME, DEFAULT_TAGS_FILE):
            continue
        new_name = clean_name(src.name, strip_copies, replacements)
        if new_name != src.name:
            plans.append((src, src.parent / new_name, "rename"))
    return plans


def cmd_rename(args) -> int:
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"Error: {root} is not a directory.", file=sys.stderr)
        return 2
    replacements = []
    if args.replace:
        for item in args.replace:
            if "=" not in item:
                print(f"Error: --replace needs OLD=NEW, got {item!r}.",
                      file=sys.stderr)
                return 2
            old, new_text = item.split("=", 1)
            replacements.append((old, new_text))
    plans = plan_rename(root, args.strip_copies, replacements,
                        args.include_hidden)
    if not plans:
        print(f"No files to rename in {root}.")
        return 0
    print(f"Planned renames in {root}: {len(plans)}")
    for src, dest, _kind in plans:
        print(f"  {src.relative_to(root)} -> {dest.name}")
    if not args.apply:
        print("\nDry-run only — nothing was renamed. "
              "Re-run with --apply to rename the files.")
        return 0
    moved, skipped, done = apply_moves(plans, root)
    if done:
        append_undo_log(undo_log_path(root), done)
        update_tags_for_moves(root / DEFAULT_TAGS_FILE, done)
    print(f"\nRenamed {moved} file(s), skipped {skipped}.")
    return 0


# ---------------------------------------------------------------------------
# content — find files by text inside them
# ---------------------------------------------------------------------------

def cmd_content(args) -> int:
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"Error: {root} is not a directory.", file=sys.stderr)
        return 2
    needle = args.text if args.case_sensitive else args.text.lower()
    exts = None
    if args.ext:
        exts = {e.lower() if e.startswith(".") else "." + e.lower()
                for e in args.ext}
    matches = []
    for p in walk_files(root, include_hidden=args.include_hidden):
        if exts is not None and p.suffix.lower() not in exts:
            continue
        if exts is None and p.suffix.lower() not in TEXT_EXTS:
            continue
        try:
            if p.stat().st_size > args.max_size:
                continue
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            hay = line if args.case_sensitive else line.lower()
            if needle in hay:
                matches.append((p, i, line.strip()))
                if len(matches) >= args.limit:
                    break
        if len(matches) >= args.limit:
            break
    if not matches:
        print(f"No files in {root} contain {args.text!r}.")
        return 0
    print(f"{len(matches)} match(es) for {args.text!r} in {root}:")
    for p, lineno, line in matches:
        print(f"  {p.relative_to(root)}:{lineno}: {line[:120]}")
    return 0


# ---------------------------------------------------------------------------
# undo — reverse logged moves
# ---------------------------------------------------------------------------

def cmd_undo(args) -> int:
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"Error: {root} is not a directory.", file=sys.stderr)
        return 2
    log_file = Path(args.log).resolve() if args.log else undo_log_path(root)
    entries = load_undo_log(log_file)
    if not entries:
        print(f"No moves logged in {log_file} — nothing to undo.")
        return 0
    if args.last:
        entries = entries[-args.last:]
    # Reverse in reverse order, so a file moved twice ends up
    # back where it started.
    plans = []
    for entry in reversed(entries):
        dest, src = Path(entry["dest"]), Path(entry["src"])
        if not dest.exists():
            print(f"  skip (already gone): {dest}")
            continue
        plans.append((dest, src, "undo"))
    if not plans:
        print("Nothing to undo — all logged destinations are already gone.")
        return 0
    print(f"Undoing {len(plans)} move(s) from {log_file}:")
    for src, dest, _kind in plans:
        print(f"  {src} -> {dest}")
    if not args.apply:
        print("\nDry-run only — nothing was moved. "
              "Re-run with --apply to undo these moves.")
        return 0
    moved, skipped, done = apply_moves(plans, root)
    if done:
        # Remove the undone entries from the log.
        remaining = load_undo_log(log_file)
        undone = {(str(s), str(d)) for s, d, _k in done}
        remaining = [e for e in remaining
                     if (e.get("dest"), e.get("src")) not in
                     {(d, s) for s, d in undone}]
        log_file.write_text(json.dumps(remaining, indent=2),
                            encoding="utf-8")
        update_tags_for_moves(root / DEFAULT_TAGS_FILE,
                              [(d, s, "undo") for s, d, _k in done])
    print(f"\nUndid {moved} move(s), skipped {skipped}.")
    return 0


# ---------------------------------------------------------------------------
# compare — side-by-side image comparison (GUI) + CLI equivalent
# ---------------------------------------------------------------------------

def image_details(path: Path) -> dict:
    """Details for one image, for a side-by-side comparison.

    Returns {"path", "name", "size_bytes", "size", "date", "date_source",
    "dimensions", "modified"}. Dimensions come from Pillow when it
    is installed, else from the stdlib JPEG/PNG readers, else None
    (never guessed). Headless-safe: no display is needed.
    """
    try:
        size = path.stat().st_size
        mtime = datetime.fromtimestamp(path.stat().st_mtime)
    except OSError:
        size, mtime = 0, None
    if is_photo(path):
        try:
            taken, source = photo_date(path)
        except OSError:
            taken, source = None, "missing"
    elif is_video(path):
        try:
            taken, source = video_date(path)
        except OSError:
            taken, source = None, "missing"
    else:
        taken, source = (mtime.date() if mtime else None), "modified"
    dims = None
    try:
        from PIL import Image
        with Image.open(path) as img:
            dims = img.size  # (width, height)
    except Exception:
        dims = _jpeg_dimensions(path) or _png_dimensions(path)
    return {
        "path": str(path),
        "name": path.name,
        "size_bytes": size,
        "size": human_size(size),
        "date": str(taken) if taken else "",
        "date_source": source,
        "dimensions": f"{dims[0]}x{dims[1]}" if dims else None,
        "modified": mtime.isoformat(timespec="seconds") if mtime else "",
    }


def find_compare_pairs(root: Path, source: str = "both",
                       within_seconds: int = 2,
                       include_hidden: bool = False) -> list:
    """Pairs/groups a user can compare side by side.

    Returns a list of {"kind": "similar"|"duplicate", "reason": ...,
    "members": [Path, ...]} with 2+ members each. Similar pairs
    come from find_similar_groups (same-time groups only — a
    dark/blank/tiny singleton has nothing to compare against);
    duplicate pairs come from find_duplicate_groups. The GUI
    shows one group at a time; the CLI lists them all.
    """
    pairs = []
    if source in ("both", "similar"):
        for g in find_similar_groups(root, within_seconds, include_hidden):
            if g["reason"] == "same-time" and len(g["members"]) >= 2:
                pairs.append({"kind": "similar", "reason": g["reason"],
                              "members": list(g["members"])})
    if source in ("both", "duplicates"):
        for g in find_duplicate_groups(root, 0, include_hidden):
            pairs.append({"kind": "duplicate", "reason": "exact-md5",
                          "members": list(g["members"])})
    return pairs


def plan_compare_keep(root: Path, keep: Path, others, holding: str):
    """Plan moving `others` to the holding folder, keeping `keep`.

    holding is "_similar" or "_duplicates". The kept file stays
    exactly where it is. Nothing is ever deleted by a compare
    decision — the other file(s) are only moved to quarantine.
    """
    if holding not in HOLDING_DIRS:
        raise ValueError(f"holding folder must be one of {sorted(HOLDING_DIRS)}")
    dest_dir = root / holding
    plans = []
    keep_resolved = keep.resolve()
    for other in others:
        other = Path(other)
        if other.resolve() == keep_resolved:
            continue
        plans.append((other, dest_dir / other.name,
                      "compare-similar" if holding == "_similar"
                      else "compare-duplicate"))
    return plans


def cmd_compare(args) -> int:
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"Error: {root} is not a directory.", file=sys.stderr)
        return 2
    pairs = find_compare_pairs(root, args.source, args.within_seconds,
                               args.include_hidden)
    if args.keep is None:
        # List mode: show every pair with details, so the user
        # can pick a keeper (in the GUI, or with --keep/--move).
        if not pairs:
            print(f"No comparable pairs found in {root} "
                  f"(source: {args.source}).")
            print("Tip: run `similar` / `duplicates` first to see "
                  "what would be compared.")
            return 0
        print(f"Found {len(pairs)} comparable group(s) in {root}:")
        for i, pair in enumerate(pairs, 1):
            print(f"\nGroup {i} [{pair['kind']}: {pair['reason']}]:")
            for m in pair["members"]:
                d = image_details(m)
                dims = d["dimensions"] or "dimensions unknown"
                print(f"  {d['name']} — {d['size']}, taken {d['date']} "
                      f"({d['date_source']}), {dims}, "
                      f"modified {d['modified']}")
            print(f"  To keep one, re-run with: compare {root} "
                  f"--keep <file-to-keep> --move <other-file> [--apply]")
        return 0
    # Keep mode: --keep plus one or more --move.
    keep = Path(args.keep).resolve()
    if not keep.is_file():
        print(f"Error: --keep file not found: {args.keep}", file=sys.stderr)
        return 2
    others = [Path(o) for o in (args.move or [])]
    if not others:
        print("Error: --keep needs at least one --move file.",
              file=sys.stderr)
        return 2
    for o in others:
        if not o.is_file():
            print(f"Error: --move file not found: {o}", file=sys.stderr)
            return 2
    # Holding folder: explicit --holding wins; otherwise a
    # duplicate source defaults to _duplicates, else _similar.
    holding = args.holding
    if holding is None:
        holding = "_duplicates" if args.source == "duplicates" else "_similar"
    try:
        plans = plan_compare_keep(root, keep, others, holding)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    if not plans:
        print("Nothing to move — the --move file(s) are the kept file.")
        return 0
    print(f"Keeping: {keep}")
    for src, dest, _kind in plans:
        print(f"  move to {holding}/: {src} -> {dest}")
    if not args.apply:
        print("\nDry-run only — nothing was moved. Re-run with --apply "
              "to move the other file(s) to "
              f"{holding}/ (never deleted).")
        return 0
    dest_dir = root / holding
    dest_dir.mkdir(parents=True, exist_ok=True)
    moved, skipped, done = apply_moves(plans, root)
    if done:
        append_undo_log(undo_log_path(root), done)
        update_tags_for_moves(root / DEFAULT_TAGS_FILE, done)
    print(f"\nMoved {moved} file(s) to {dest_dir}, skipped {skipped}. "
          f"The kept file stayed where it was. Nothing was deleted.")
    return 0


# ---------------------------------------------------------------------------
# purge — retention for the _similar/ and _duplicates/ holding folders
# ---------------------------------------------------------------------------

def _moved_time_for(log_entries: list, path: Path):
    """When a file was moved into quarantine, per the undo log.

    Returns an ISO timestamp string, or None if the file is not
    in the log (e.g. it was placed there by hand, or the log was
    cleared) — callers then fall back to the file's modified date.
    """
    target = str(path.resolve())
    for entry in reversed(log_entries):
        if str(Path(entry.get("dest", "")).resolve()) == target:
            return entry.get("time")
    return None


def find_purge_candidates(root: Path, days: int = 30,
                          folders=("similar", "duplicates")) -> list:
    """Files in the holding folders older than `days`.

    Only ever looks inside root/_similar and root/_duplicates —
    nothing outside those two folders is ever returned. Age is
    counted from the date the file was moved into quarantine
    (from .organiser-moves.json) when that is known, otherwise
    from the file's modified date. Returns a list of dicts with
    path, folder, size, moved_time, basis and age_days.
    """
    if days < 0:
        raise ValueError("days must be 0 or more")
    wanted = set()
    if "similar" in folders:
        wanted.add("_similar")
    if "duplicates" in folders:
        wanted.add("_duplicates")
    log_entries = load_undo_log(undo_log_path(root))
    now = datetime.now()
    candidates = []
    for holding in sorted(wanted):
        holding_dir = root / holding
        if not holding_dir.is_dir():
            continue
        for p in sorted(holding_dir.rglob("*")):
            if p.is_symlink() or not p.is_file():
                continue
            # Defence in depth: never report a file outside the
            # holding folder, whatever the walk yields.
            try:
                p.relative_to(holding_dir.resolve())
            except ValueError:
                continue
            moved_time = _moved_time_for(log_entries, p)
            if moved_time:
                try:
                    ref = datetime.fromisoformat(moved_time)
                    basis = "moved"
                except ValueError:
                    ref = datetime.fromtimestamp(p.stat().st_mtime)
                    basis, moved_time = "modified", None
            else:
                ref = datetime.fromtimestamp(p.stat().st_mtime)
                basis = "modified"
            age_days = (now - ref).total_seconds() / 86400
            if age_days > days:
                candidates.append({
                    "path": str(p),
                    "folder": holding,
                    "size_bytes": p.stat().st_size,
                    "size": human_size(p.stat().st_size),
                    "moved_time": moved_time or ref.isoformat(timespec="seconds"),
                    "basis": basis,
                    "age_days": round(age_days, 1),
                })
    candidates.sort(key=lambda c: c["age_days"], reverse=True)
    return candidates


def quarantine_summary(root: Path) -> dict:
    """Counts/sizes in the holding folders (for report / GUI)."""
    out = {}
    for holding in ("_similar", "_duplicates"):
        d = root / holding
        files = [p for p in d.rglob("*")] if d.is_dir() else []
        files = [p for p in files if p.is_file() and not p.is_symlink()]
        out[holding] = {
            "files": len(files),
            "size_bytes": sum(p.stat().st_size for p in files
                              if p.exists()),
        }
    return out


def append_purge_log(log_file: Path, purged: list) -> None:
    """Record permanently deleted files (for audit, never purged)."""
    entries = []
    if log_file.exists():
        try:
            data = json.loads(log_file.read_text(encoding="utf-8"))
            entries = data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            entries = []
    now = datetime.now().isoformat(timespec="seconds")
    for c in purged:
        entries.append({"time": now, "path": c["path"],
                        "size_bytes": c["size_bytes"],
                        "moved_time": c.get("moved_time"),
                        "basis": c.get("basis"),
                        "folder": c.get("folder")})
    log_file.parent.mkdir(parents=True, exist_ok=True)
    log_file.write_text(json.dumps(entries, indent=2), encoding="utf-8")


def cmd_purge(args) -> int:
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"Error: {root} is not a directory.", file=sys.stderr)
        return 2
    if args.days < 0:
        print("Error: --days must be 0 or more.", file=sys.stderr)
        return 2
    folders = ("similar", "duplicates")
    if args.folder == "similar":
        folders = ("similar",)
    elif args.folder == "duplicates":
        folders = ("duplicates",)
    candidates = find_purge_candidates(root, args.days, folders)
    holding_names = " and ".join(
        "_similar" if f == "similar" else "_duplicates" for f in folders)
    if not candidates:
        print(f"No files in {holding_names} are older than "
              f"{args.days} day(s) — nothing to purge.")
        print("Only files inside _similar/ and _duplicates/ are ever "
              "purged; everything else in the folder is untouched.")
        return 0
    total = sum(c["size_bytes"] for c in candidates)
    print(f"Files in {holding_names} older than {args.days} day(s): "
          f"{len(candidates)} file(s), {human_size(total)} in total.")
    print("These would be PERMANENTLY DELETED — they are in quarantine "
          "now, so deleting them is the only deletion this tool does.")
    for c in candidates:
        print(f"  {c['age_days']:>6} days old ({c['basis']}: "
              f"{c['moved_time']})  {c['size']:>10}  {c['path']}")
    if not args.apply:
        print("\nDry-run only — nothing was deleted. Re-run with "
              "--apply to permanently delete these files.")
        return 0
    deleted, skipped = 0, 0
    purged = []
    for c in candidates:
        p = Path(c["path"])
        # Re-verify, at deletion time, that the file is still
        # inside a holding folder and still old enough.
        try:
            resolved = p.resolve()
            if not any(resolved.is_relative_to((root / h).resolve())
                       for h in ("_similar", "_duplicates")):
                print(f"  skip (not in a holding folder): {p}",
                      file=sys.stderr)
                skipped += 1
                continue
        except OSError:
            skipped += 1
            continue
        try:
            p.unlink()
            purged.append(c)
            deleted += 1
        except OSError as e:
            print(f"  ERROR deleting {p}: {e}", file=sys.stderr)
            skipped += 1
    if purged:
        append_purge_log(root / PURGE_LOG_NAME, purged)
        # Purged files can no longer be undone: drop their entries
        # from the undo log so `undo` does not try to restore them.
        log_file = undo_log_path(root)
        remaining = load_undo_log(log_file)
        purged_dests = {str(Path(c["path"]).resolve()) for c in purged}
        kept = [e for e in remaining
                if str(Path(e.get("dest", "")).resolve())
                not in purged_dests]
        if len(kept) != len(remaining):
            log_file.write_text(json.dumps(kept, indent=2),
                                encoding="utf-8")
        # Remove any subfolders inside the holding folders that
        # are now empty (holding folders themselves stay).
        for holding in ("_similar", "_duplicates"):
            hd = root / holding
            if hd.is_dir():
                for d in sorted(hd.rglob("*"), reverse=True):
                    if d.is_dir() and d != hd and not any(d.iterdir()):
                        try:
                            d.rmdir()
                        except OSError:
                            pass
    print(f"\nPermanently deleted {deleted} file(s), skipped {skipped}. "
          f"Recorded in {PURGE_LOG_NAME}.")
    return 0


# ---------------------------------------------------------------------------
# changes — "what's changed since the last snapshot?"
# ---------------------------------------------------------------------------

def snapshot_path(root: Path) -> Path:
    return root / SNAPSHOT_NAME


def build_snapshot(root: Path, include_hidden: bool = False,
                   hash_files: bool = True) -> dict:
    """A snapshot of a folder: every file's size, mtime and MD5.

    Files over SNAPSHOT_HASH_LIMIT (100 MB) are listed with
    "md5": null — they can still be reported as new or deleted,
    but cannot be recognised as moved. Tool state files (the
    snapshot itself, undo/purge logs, tags store, weekly report)
    are never included. With hash_files=False no file is hashed:
    the snapshot is then only usable for a cheap new/gone/size
    comparison (used by `report`).
    """
    files = {}
    total = 0
    for p in walk_files(root, include_hidden=include_hidden):
        if p.name in SNAPSHOT_EXCLUDE:
            continue
        try:
            st = p.stat()
        except OSError:
            continue
        md5 = None
        if hash_files and st.st_size <= SNAPSHOT_HASH_LIMIT:
            try:
                md5 = md5_of(p)
            except OSError:
                md5 = None
        files[str(p.relative_to(root))] = {
            "size_bytes": st.st_size,
            "mtime": datetime.fromtimestamp(st.st_mtime).isoformat(
                timespec="seconds"),
            "md5": md5,
        }
        total += st.st_size
    return {
        "created": datetime.now().isoformat(timespec="seconds"),
        "root": str(root),
        "total_files": len(files),
        "total_size_bytes": total,
        "files": files,
    }


def load_snapshot(root: Path):
    """The saved snapshot for a folder, or None if there is none
    (or it is unreadable / not a snapshot)."""
    path = snapshot_path(root)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) \
            and isinstance(data.get("files"), dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def save_snapshot(root: Path, data: dict) -> None:
    snapshot_path(root).write_text(json.dumps(data, indent=2),
                                   encoding="utf-8")


def diff_snapshots(old_files: dict, new_files: dict) -> dict:
    """Diff two snapshots (dicts of relpath -> file info).

    Returns {"added", "moved", "deleted", "new_duplicate_groups",
    "old_total_files", "new_total_files", "size_change_bytes"}.
    A file counts as "moved" (rather than deleted + new) when a
    removed file's (MD5, size) matches an added file's — so moved
    detection only works for files whose MD5 was stored (under
    the 100 MB hash limit). "New duplicate groups" are MD5 groups
    present now that were not in the old snapshot.
    """
    added = [r for r in new_files if r not in old_files]
    removed = [r for r in old_files if r not in new_files]
    by_hash = defaultdict(list)
    for rel in added:
        info = new_files[rel]
        if info.get("md5"):
            by_hash[(info["md5"], info["size_bytes"])].append(rel)
    moved, deleted, used = [], [], set()
    for rel in removed:
        info = old_files[rel]
        key = (info.get("md5"), info["size_bytes"]) \
            if info.get("md5") else None
        cands = by_hash.get(key, []) if key else []
        match = next((c for c in cands if c not in used), None)
        if match:
            moved.append((rel, match))
            used.add(match)
        else:
            deleted.append(rel)
    added = [r for r in added if r not in used]

    def dup_groups(files):
        by = defaultdict(list)
        for rel, info in files.items():
            if info.get("md5"):
                by[info["md5"]].append(rel)
        return {h: sorted(m) for h, m in by.items() if len(m) > 1}

    old_groups = dup_groups(old_files)
    new_groups = dup_groups(new_files)
    new_dup = {h: m for h, m in new_groups.items() if h not in old_groups}
    old_total = sum(i["size_bytes"] for i in old_files.values())
    new_total = sum(i["size_bytes"] for i in new_files.values())
    return {
        "added": sorted(added),
        "moved": sorted(moved),
        "deleted": sorted(deleted),
        "new_duplicate_groups": new_dup,
        "old_total_files": len(old_files),
        "new_total_files": len(new_files),
        "size_change_bytes": new_total - old_total,
    }


def _since_date(text: str):
    """Parse --since: 'LAST' (the saved snapshot) or YYYY-MM-DD.

    Returns a date, or None for LAST. Raises ValueError on a bad
    date, so the CLI can report it cleanly.
    """
    if text is None or text.upper() == "LAST":
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(
            f"cannot parse --since {text!r} — use YYYY-MM-DD or LAST")


def _print_change_list(title: str, items, limit: int) -> None:
    print(f"  {title}: {len(items)}")
    for item in items[:limit]:
        print(f"    {item}")
    if len(items) > limit:
        print(f"    … and {len(items) - limit} more")


def cmd_changes(args) -> int:
    """Report what changed in a folder since the last snapshot.

    First run: there is no snapshot yet, so one is created and
    saved to .organiser-snapshot.json in the folder, and the
    command says so. Later runs diff the folder against it:
    new files, moved files (same content, new path), deleted
    files, big new files, new duplicate groups, and the total
    size change. --since DATE limits the report to changes
    involving files modified on or after that date; --update
    saves a fresh snapshot after reporting. Nothing is moved
    or deleted — this command only reads files and writes the
    snapshot.
    """
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"Error: {root} is not a directory.", file=sys.stderr)
        return 2
    try:
        since = _since_date(args.since)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2

    old = load_snapshot(root)
    if old is None:
        snap = build_snapshot(root, args.include_hidden)
        save_snapshot(root, snap)
        print(f"No snapshot found in {root} — created one "
              f"({snap['total_files']} files, "
              f"{human_size(snap['total_size_bytes'])}).")
        print(f"Saved to {SNAPSHOT_NAME}. Run `changes {root}` again "
              f"later to see what has changed since now.")
        return 0

    if old.get("root") and old["root"] != str(root):
        print(f"Note: the snapshot was taken in {old['root']}, "
              f"not {root} — the folder has moved since. "
              f"Comparing by relative paths anyway.")
    new = build_snapshot(root, args.include_hidden)
    diff = diff_snapshots(old["files"], new["files"])

    # --since DATE: only changes involving files modified on or
    # after that date (new/moved files by their current mtime,
    # deleted files by the mtime stored in the snapshot).
    if since is not None:
        def mtime_of(files, rel):
            try:
                return datetime.fromisoformat(
                    files[rel]["mtime"]).date()
            except (KeyError, ValueError):
                return None
        diff["added"] = [r for r in diff["added"]
                         if (mtime_of(new["files"], r) or date.min) >= since]
        diff["moved"] = [(a, b) for a, b in diff["moved"]
                         if (mtime_of(new["files"], b) or date.min) >= since]
        diff["deleted"] = [r for r in diff["deleted"]
                           if (mtime_of(old["files"], r)
                               or date.min) >= since]
        # Duplicate groups and the size change are for the whole
        # folder, so they are not filtered — say so below.
    big_new = [r for r in diff["added"]
               if new["files"][r]["size_bytes"] >= args.big_size]

    created = old.get("created", "unknown date")
    print(f"Changes in {root} since snapshot ({created}):")
    if since is not None:
        print(f"  (only changes for files modified on or after {since}; "
              f"duplicate groups and size change are for the whole folder)")
    _print_change_list("New files", diff["added"], args.limit)
    print("  Moved files "
          f"(same content, new path): {len(diff['moved'])}")
    for old_rel, new_rel in diff["moved"][:args.limit]:
        print(f"    {old_rel} -> {new_rel}")
    if len(diff["moved"]) > args.limit:
        print(f"    … and {len(diff['moved']) - args.limit} more")
    _print_change_list("Deleted files", diff["deleted"], args.limit)
    print(f"  Big new files (over {human_size(args.big_size)}): "
          f"{len(big_new)}")
    for rel in big_new[:args.limit]:
        print(f"    {human_size(new['files'][rel]['size_bytes']):>10}  {rel}")
    if len(big_new) > args.limit:
        print(f"    … and {len(big_new) - args.limit} more")
    print(f"  New duplicate groups: {len(diff['new_duplicate_groups'])}")
    for h, members in list(diff["new_duplicate_groups"].items())[:5]:
        print(f"    MD5 {h[:12]}…: {', '.join(members)}")
    if len(diff["new_duplicate_groups"]) > 5:
        print(f"    … and {len(diff['new_duplicate_groups']) - 5} more group(s)")
    change = diff["size_change_bytes"]
    sign = "+" if change >= 0 else "-"
    print(f"  Total files: {diff['old_total_files']} -> "
          f"{diff['new_total_files']}")
    print(f"  Total size change: {sign}{human_size(abs(change))}")
    if not diff["added"] and not diff["moved"] and not diff["deleted"]:
        print("  Nothing changed since the snapshot.")
    if args.update:
        save_snapshot(root, new)
        print(f"\nSnapshot updated ({new['total_files']} files) — "
              f"saved to {SNAPSHOT_NAME}.")
    else:
        print(f"\nSnapshot not updated — re-run with --update to record "
              f"the folder as it is now.")
    return 0


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------

def build_report_data(root: Path, include_hidden: bool, top: int) -> dict:
    """Collect report data as a dict (also used for --export)."""
    files = list(walk_files(root, include_hidden=include_hidden))
    total_size = 0
    by_ext = Counter()
    largest = []
    photos = undated = videos = 0
    for p in files:
        try:
            size = p.stat().st_size
        except OSError:
            continue
        total_size += size
        by_ext[p.suffix.lower() or "(no extension)"] += 1
        largest.append((size, str(p.relative_to(root))))
        if is_photo(p):
            photos += 1
            _taken, source = photo_date(p)
            if source == "modified":
                undated += 1
        if is_video(p):
            videos += 1
    largest.sort(key=lambda r: r[0], reverse=True)
    groups = find_duplicate_groups(root, 0, include_hidden)
    dup_extra = sum(g["size"] * (len(g["members"]) - 1) for g in groups)
    empties = find_empty_dirs(root, include_hidden)
    large = find_large_files(root, 100 * 1024 * 1024, include_hidden)
    installers = find_old_installers(root, 180, include_hidden)
    similar = find_similar_groups(root, include_hidden=include_hidden)
    quarantine = quarantine_summary(root)
    purgeable = find_purge_candidates(root, 30)
    snap = load_snapshot(root)
    changes_summary = None
    if snap is not None:
        # Cheap comparison only (no hashing): new / gone / size
        # change, so a file that moved shows as gone + new here —
        # run `changes` for the full moved/deleted split.
        current = build_snapshot(root, include_hidden, hash_files=False)
        d = diff_snapshots(snap["files"], current["files"])
        changes_summary = {
            "snapshot_created": snap.get("created"),
            "new_files": len(d["added"]),
            "gone_files": len(d["moved"]) + len(d["deleted"]),
            "size_change_bytes": d["size_change_bytes"],
        }
    return {
        "root": str(root),
        "total_files": len(files),
        "total_size_bytes": total_size,
        "total_size": human_size(total_size),
        "photos": photos,
        "undated_photos": undated,
        "videos": videos,
        "duplicate_groups": len(groups),
        "duplicate_extra_bytes": dup_extra,
        "duplicate_extra": human_size(dup_extra),
        "by_extension": dict(by_ext.most_common(10)),
        "largest": [{"size_bytes": s, "size": human_size(s), "path": p}
                    for s, p in largest[:top]],
        "empty_folders": [str(d.relative_to(root)) for d in empties],
        "large_files_100mb_plus": [
            {"size_bytes": s, "size": human_size(s), "path": str(p.relative_to(root))}
            for s, p in large[:top]],
        "old_installers_180d_plus": [
            str(p.relative_to(root)) for p in installers],
        "similar_groups": len(similar),
        "similar_files": sum(len(g["members"]) for g in similar),
        "quarantine": {
            name: {"files": v["files"],
                   "size": human_size(v["size_bytes"]),
                   "size_bytes": v["size_bytes"]}
            for name, v in quarantine.items()},
        "purgeable_30d_plus": len(purgeable),
        "purgeable_30d_plus_bytes": sum(c["size_bytes"] for c in purgeable),
        "changes_since_snapshot": changes_summary,
    }


def cmd_report(args) -> int:
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"Error: {root} is not a directory.", file=sys.stderr)
        return 2

    data = build_report_data(root, args.include_hidden, args.top)
    print(f"Report for {root}")
    print(f"  Total files: {data['total_files']}")
    print(f"  Total size:  {data['total_size']}")
    print(f"  Photos:      {data['photos']} ({data['undated_photos']} undated — no EXIF or "
          f"filename date, so modified date would be used)")
    print(f"  Videos:      {data['videos']}")
    print(f"  Duplicate groups: {data['duplicate_groups']} "
          f"({data['duplicate_extra']} in extra copies)")
    print(f"  Similar-photo groups: {data['similar_groups']} "
          f"({data['similar_files']} file(s)) — heuristic, see `similar`")
    print(f"  Empty folders: {len(data['empty_folders'])} — "
          f"see `empty` to list/remove them")
    print(f"  Files 100 MB+: {len(data['large_files_100mb_plus'])}")
    print(f"  Old installers (180d+): {len(data['old_installers_180d_plus'])}")
    print(f"  In quarantine (_similar/: {data['quarantine']['_similar']['files']} "
          f"files, {data['quarantine']['_similar']['size']}; "
          f"_duplicates/: {data['quarantine']['_duplicates']['files']} "
          f"files, {data['quarantine']['_duplicates']['size']}) — "
          f"{data['purgeable_30d_plus']} file(s) older than 30 days, "
          f"see `purge`")
    if data["changes_since_snapshot"] is None:
        print("  Changes since snapshot: no snapshot yet — run "
              "`changes <folder>` to create one")
    else:
        c = data["changes_since_snapshot"]
        created = (c["snapshot_created"] or "")[:10] or "unknown date"
        sign = "+" if c["size_change_bytes"] >= 0 else "-"
        print(f"  Changes since snapshot ({created}): "
              f"{c['new_files']} new, {c['gone_files']} gone, "
              f"size change {sign}"
              f"{human_size(abs(c['size_change_bytes']))} — "
              f"see `changes` for the moved/deleted detail")
    print("  By extension:")
    for ext, count in data["by_extension"].items():
        print(f"    {ext}: {count}")
    print(f"  Largest {min(args.top, len(data['largest']))} file(s):")
    for item in data["largest"]:
        print(f"    {item['size']:>10}  {item['path']}")
    if args.export:
        out = Path(args.export)
        if args.format == "json" or out.suffix.lower() == ".json":
            out.write_text(json.dumps(data, indent=2), encoding="utf-8")
        else:
            lines = [f"Report for {root}",
                     f"Total files: {data['total_files']}",
                     f"Total size: {data['total_size']}",
                     f"Photos: {data['photos']} "
                     f"({data['undated_photos']} undated)",
                     f"Videos: {data['videos']}",
                     f"Duplicate groups: {data['duplicate_groups']} "
                     f"({data['duplicate_extra']} in extra copies)",
                     f"Similar-photo groups: {data['similar_groups']}",
                     f"Empty folders: {len(data['empty_folders'])}",
                     f"Old installers: {len(data['old_installers_180d_plus'])}",
                     f"Quarantine: _similar {data['quarantine']['_similar']['files']} "
                     f"files, _duplicates {data['quarantine']['_duplicates']['files']} files, "
                     f"{data['purgeable_30d_plus']} older than 30 days",
                     f"Changes since snapshot: "
                     + ("no snapshot yet — run `changes` to create one"
                        if data["changes_since_snapshot"] is None else
                        f"{data['changes_since_snapshot']['new_files']} new, "
                        f"{data['changes_since_snapshot']['gone_files']} gone, "
                        f"size change "
                        f"{data['changes_since_snapshot']['size_change_bytes']} bytes")]
            out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\nReport exported to {out}")
    return 0


# ---------------------------------------------------------------------------
# schedule — a weekly preview/report on a timer (never auto-apply)
# ---------------------------------------------------------------------------

def parse_schedule_time(text: str):
    """'HH:MM' -> (hour, minute). Raises ValueError on bad input."""
    try:
        hour_s, minute_s = text.split(":")
        hour, minute = int(hour_s), int(minute_s)
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError
        return hour, minute
    except ValueError:
        raise ValueError(
            f"cannot parse time {text!r} — use HH:MM, e.g. 09:00")


def schedule_report_command(folder: Path, report_path: Path) -> str:
    """The exact command the schedule runs: a report preview only.

    Never contains --apply: the scheduled job only writes a
    report file, it never moves or deletes anything.
    """
    organiser_py = str(Path(__file__).resolve())
    exe = sys.executable or "python3"
    return (f'"{exe}" "{organiser_py}" report "{folder}" '
            f'--export "{report_path}"')


def build_schedule_script(folder: Path, report_path: Path,
                          windows: bool) -> str:
    """The script the timer runs: a .bat on Windows, a .sh elsewhere."""
    cmd = schedule_report_command(folder, report_path)
    header = ("File Organiser weekly preview — report only.\n"
              "This never moves or deletes files; it only writes a report.")
    if windows:
        return ("@echo off\nREM "
                + header.replace("\n", "\nREM ") + "\n" + cmd + "\n")
    return ("#!/bin/sh\n# "
            + header.replace("\n", "\n# ") + "\n" + cmd + "\n")


def build_cron_line(script_path: Path, day: str, time_text: str) -> str:
    """A crontab line for the weekly preview, e.g. '0 9 * * 0 ...'."""
    hour, minute = parse_schedule_time(time_text)
    dow = SCHEDULE_WEEKDAYS[day.upper()]
    return (f"{minute} {hour} * * {dow} \"{script_path}\"  "
            f"# {SCHEDULE_MARKER}")


def build_schtasks_command(script_path: Path, name: str, day: str,
                           time_text: str) -> str:
    """The schtasks command that creates the weekly task on Windows."""
    parse_schedule_time(time_text)  # validates HH:MM
    return (f'schtasks /create /tn "{name}" /tr "\\"{script_path}\\"" '
            f"/sc weekly /d {day.upper()} /st {time_text} /f")


def schtasks_create_args(script_path: Path, name: str, day: str,
                         time_text: str) -> list:
    """Same as build_schtasks_command, as an argv list (no shell)."""
    return ["schtasks", "/create", "/tn", name, "/tr",
            f'"{script_path}"', "/sc", "weekly", "/d", day.upper(),
            "/st", time_text, "/f"]


def generate_schedule(folder, day=DEFAULT_SCHEDULE_DAY,
                      time_text=DEFAULT_SCHEDULE_TIME, report_path=None,
                      script_path=None, windows=None) -> dict:
    """Write the weekly-preview script; return its details.

    Does NOT install anything — installing is install_schedule().
    Returns {"script", "report", "windows", "command",
    "install_hint", "day", "time"}. "command" is the cron line on
    Linux/mac or the schtasks command on Windows; either way it
    only runs `report --export ...`, never --apply.
    """
    folder = Path(folder).resolve()
    report_path = Path(report_path).resolve() if report_path \
        else folder / WEEKLY_REPORT_NAME
    if windows is None:
        windows = os.name == "nt"
    if script_path is None:
        script_path = folder / ("organiser-weekly-preview.bat" if windows
                                else "organiser-weekly-preview.sh")
    else:
        script_path = Path(script_path).resolve()
    script_path.write_text(
        build_schedule_script(folder, report_path, windows),
        encoding="utf-8")
    if not windows:
        script_path.chmod(0o755)
    if windows:
        command = build_schtasks_command(script_path, SCHEDULE_TASK_NAME,
                                         day, time_text)
        hint = ("Run this in Command Prompt / PowerShell to create "
                "the scheduled task:\n  " + command)
    else:
        command = build_cron_line(script_path, day, time_text)
        hint = ("Add this line to your crontab (crontab -e):\n  " + command)
    return {"script": str(script_path), "report": str(report_path),
            "windows": windows, "command": command, "install_hint": hint,
            "day": day.upper(), "time": time_text}


def _read_crontab() -> str:
    """Current crontab text, or "" if there is none / crontab missing."""
    try:
        r = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    except OSError:
        return ""
    return r.stdout if r.returncode == 0 else ""


def install_cron_line(line: str):
    """Append a cron line, replacing any older file-organiser one.

    Returns (ok, error_text). Existing crontab entries are kept.
    """
    current = _read_crontab()
    lines = [l for l in current.splitlines() if SCHEDULE_MARKER not in l]
    lines.append(line)
    try:
        r = subprocess.run(["crontab", "-"],
                           input="\n".join(lines) + "\n",
                           capture_output=True, text=True)
    except OSError as e:
        return False, str(e)
    if r.returncode == 0:
        return True, ""
    return False, (r.stdout + r.stderr).strip()


def install_schedule(generated: dict, name: str = SCHEDULE_TASK_NAME):
    """Install the generated weekly preview into the system timer.

    Windows: schtasks /create. Linux/mac: append the cron line.
    Returns (ok, message). On failure the message includes the
    command to run by hand, so the user can still set it up.
    """
    if generated["windows"]:
        try:
            r = subprocess.run(
                schtasks_create_args(Path(generated["script"]), name,
                                     generated["day"], generated["time"]),
                capture_output=True, text=True)
        except OSError as e:
            return False, (f"Could not run schtasks: {e}\n"
                           f"Create the task yourself with:\n  "
                           f"{generated['command']}")
        if r.returncode == 0:
            return True, (f'Scheduled task "{name}" created — it runs '
                          f"every {generated['day']} at "
                          f"{generated['time']}.")
        detail = (r.stdout + r.stderr).strip()
        return False, (f"Could not create the scheduled task "
                       f"(schtasks exit {r.returncode}): {detail}\n"
                       f"Create it yourself with:\n  {generated['command']}")
    ok, err = install_cron_line(generated["command"])
    if ok:
        return True, (f"Cron entry added — the weekly preview runs every "
                      f"{generated['day']} at {generated['time']}.")
    return False, (f"Could not install the cron entry: {err}\n"
                   f"Add this line yourself (crontab -e):\n  "
                   f"{generated['command']}")


def query_schedule(name: str = SCHEDULE_TASK_NAME):
    """(found, text) describing the scheduled weekly preview, if any."""
    if os.name == "nt":
        try:
            r = subprocess.run(["schtasks", "/query", "/tn", name,
                                "/fo", "LIST", "/v"],
                               capture_output=True, text=True)
        except OSError as e:
            return False, f"Could not query the Task Scheduler: {e}"
        if r.returncode == 0:
            return True, r.stdout.strip()
        return False, (f'No scheduled task named "{name}" was found. '
                       f"({(r.stdout + r.stderr).strip()})")
    current = _read_crontab()
    found = [l for l in current.splitlines() if SCHEDULE_MARKER in l]
    if found:
        return True, "\n".join(found)
    return False, "No file-organiser weekly preview in the crontab."


def remove_schedule(name: str = SCHEDULE_TASK_NAME):
    """Remove the scheduled weekly preview. Returns (ok, message).

    Only the schedule entry is removed — the generated script
    file is left in place, for the user to delete or keep.
    """
    if os.name == "nt":
        try:
            r = subprocess.run(["schtasks", "/delete", "/tn", name, "/f"],
                               capture_output=True, text=True)
        except OSError as e:
            return False, f"Could not reach the Task Scheduler: {e}"
        if r.returncode == 0:
            return True, f'Scheduled task "{name}" removed.'
        return False, (f'No scheduled task named "{name}" was found. '
                       f"({(r.stdout + r.stderr).strip()})")
    current = _read_crontab()
    if SCHEDULE_MARKER not in current:
        return False, "No file-organiser weekly preview in the crontab."
    lines = [l for l in current.splitlines() if SCHEDULE_MARKER not in l]
    try:
        r = subprocess.run(["crontab", "-"],
                           input="\n".join(lines) + ("\n" if lines else ""),
                           capture_output=True, text=True)
    except OSError as e:
        return False, str(e)
    if r.returncode == 0:
        return True, "Cron entry for the weekly preview removed."
    return False, (r.stdout + r.stderr).strip()


def cmd_schedule(args) -> int:
    """Add, list or remove the weekly preview schedule.

    --add writes a small script (a .bat on Windows, a .sh on
    Linux/mac) that runs `organiser.py report <folder> --export
    <report>` — preview only, never --apply — and installs it as
    a weekly scheduled task (schtasks on Windows, a cron entry on
    Linux/mac). --script-only writes the script and prints the
    command instead of installing it. --list shows the current
    schedule; --remove takes it out again. The script file itself
    is never removed by --remove.
    """
    if args.list:
        found, text = query_schedule(args.name)
        print("Scheduled weekly preview:" if found else
              "No weekly preview is scheduled.")
        print(text)
        if not found:
            print("Create one with: schedule --add --folder <folder>")
        return 0
    if args.remove:
        ok, msg = remove_schedule(args.name)
        print(msg)
        if ok:
            print("The generated script file was left in place — "
                  "delete it yourself if you no longer want it.")
        return 0 if ok else 1
    if args.add:
        if not args.folder:
            print("Error: schedule --add needs --folder <folder>.",
                  file=sys.stderr)
            return 2
        folder = Path(args.folder).resolve()
        if not folder.is_dir():
            print(f"Error: {folder} is not a directory.", file=sys.stderr)
            return 2
        try:
            generated = generate_schedule(folder, args.day, args.time,
                                          args.report, args.script)
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            return 2
        print(f"Weekly preview script written to {generated['script']}")
        print(f"It runs a report on {folder}, saving to "
              f"{generated['report']}")
        print("Preview/report only — it never moves or deletes files "
              "(no --apply anywhere in the script or the schedule).")
        if args.script_only:
            print(generated["install_hint"])
            print("Nothing was installed — run the command above to "
                  "create the schedule.")
            return 0
        ok, msg = install_schedule(generated, args.name)
        print(msg)
        if not ok:
            print("The script is still there — create the schedule "
                  "yourself with the command above.")
            return 1
        return 0
    print("Error: schedule needs one of --add, --list or --remove.",
          file=sys.stderr)
    return 2


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="organiser.py",
        description="Multi-purpose file organiser: organise photos and "
                    "files, find duplicates, search, tag and report. "
                    "Dry-run is the default — use --apply to move files. "
                    "Files are never deleted, except by `purge` (only "
                    "inside _similar/ and _duplicates/, only with --apply).")
    parser.add_argument("--version", action="version",
                        version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("organise", help="Organise photos by date and "
                       "other files by type (dry-run by default).")
    p.add_argument("path", help="Folder to organise")
    p.add_argument("--apply", action="store_true",
                   help="Actually move files (default is a dry-run preview)")
    p.add_argument("--mode", choices=["all", "photos", "files", "videos"],
                   default="all", help="What to organise (default: all)")
    p.add_argument("--include-hidden", action="store_true",
                   help="Include hidden files and folders")
    p.set_defaults(func=cmd_organise)

    p = sub.add_parser("takeout", help="Sort a Google Photos Takeout "
                       "export back into Photos/YYYY/MM/ using the "
                       "Takeout JSON sidecars for the taken date "
                       "(dry-run by default).")
    p.add_argument("path", help="Folder holding the Takeout export "
                   "(e.g. Takeout/Google Photos)")
    p.add_argument("--apply", action="store_true",
                   help="Actually move files (default is a dry-run preview)")
    p.add_argument("--mode", choices=["all", "photos", "videos"],
                   default="all", help="What to sort (default: all)")
    p.add_argument("--include-hidden", action="store_true")
    p.set_defaults(func=cmd_takeout)

    p = sub.add_parser("duplicates", help="Find exact duplicates by MD5 "
                       "hash (dry-run by default).")
    p.add_argument("path", help="Folder to check")
    p.add_argument("--apply", action="store_true",
                   help="Move extra copies to _duplicates/ (never delete)")
    p.add_argument("--min-size", type=parse_size, default=0,
                   help="Ignore files smaller than this, e.g. 1KB (default: 0)")
    p.add_argument("--include-hidden", action="store_true")
    p.set_defaults(func=cmd_duplicates)

    p = sub.add_parser("search", help="Search files by name, extension, "
                       "size and date.")
    p.add_argument("path", help="Folder to search")
    p.add_argument("--name", help="Substring to match in the filename")
    p.add_argument("--ext", help="Extension to match, e.g. .jpg")
    p.add_argument("--min-size", type=parse_size, help="e.g. 1MB")
    p.add_argument("--max-size", type=parse_size, help="e.g. 10MB")
    p.add_argument("--after", type=parse_date,
                   help="Modified on or after YYYY-MM-DD")
    p.add_argument("--before", type=parse_date,
                   help="Modified on or before YYYY-MM-DD")
    p.add_argument("--limit", type=int, help="Maximum results to show")
    p.add_argument("--contains", help="Text that must appear inside the file")
    p.add_argument("--include-hidden", action="store_true")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("similar", help="Find similar / dark / blank "
                       "photos — heuristic, preview by default.")
    p.add_argument("path", help="Folder to check")
    p.add_argument("--apply", action="store_true",
                   help="Move flagged files to _similar/ (never delete)")
    p.add_argument("--within-seconds", type=int, default=2,
                   help="Photos this close in time count as a burst "
                   "(default: 2)")
    p.add_argument("--include-hidden", action="store_true")
    p.set_defaults(func=cmd_similar)

    p = sub.add_parser("empty", help="List empty folders (verified by "
                       "file count, never by size).")
    p.add_argument("path", help="Folder to check")
    p.add_argument("--apply", action="store_true",
                   help="Actually remove (with --remove-empty)")
    p.add_argument("--remove-empty", action="store_true",
                   help="Remove the verified-empty folders listed")
    p.add_argument("--include-hidden", action="store_true")
    p.set_defaults(func=cmd_empty)

    p = sub.add_parser("large", help="List large files and old installers.")
    p.add_argument("path", help="Folder to check")
    p.add_argument("--min-size", type=parse_size, default="100MB",
                   help="Minimum size, e.g. 100MB (default: 100MB)")
    p.add_argument("--top", type=int, default=10,
                   help="How many largest files to list (default: 10)")
    p.add_argument("--installers", action="store_true",
                   help="Also list installer files older than --older-than")
    p.add_argument("--older-than", type=int, default=180,
                   help="Installer age in days (default: 180)")
    p.add_argument("--include-hidden", action="store_true")
    p.set_defaults(func=cmd_large)

    p = sub.add_parser("sort", help="Sort a Downloads-style folder into "
                       "Music / Games / Films / Work Files / Learning / "
                       "Books / Installers (dry-run by default).")
    p.add_argument("path", help="Folder to sort (e.g. Downloads)")
    p.add_argument("--dest", help="Destination root for the categories "
                   "(default: the folder itself)")
    p.add_argument("--apply", action="store_true",
                   help="Actually move files (default is a dry-run preview)")
    p.add_argument("--include-hidden", action="store_true")
    p.set_defaults(func=cmd_sort)

    p = sub.add_parser("rename", help="Bulk rename files (preview first).")
    p.add_argument("path", help="Folder to rename files in")
    p.add_argument("--strip-copies", action="store_true",
                   help="Remove ' (1)', ' (2)', ' - Copy' suffixes")
    p.add_argument("--replace", action="append", metavar="OLD=NEW",
                   help="Replace text in filenames (repeatable)")
    p.add_argument("--apply", action="store_true",
                   help="Actually rename files (default is a dry-run preview)")
    p.add_argument("--include-hidden", action="store_true")
    p.set_defaults(func=cmd_rename)

    p = sub.add_parser("content", help="Find files by text inside them.")
    p.add_argument("path", help="Folder to search")
    p.add_argument("--text", required=True, help="Text to look for")
    p.add_argument("--ext", action="append",
                   help="Only these extensions, e.g. --ext .txt (repeatable)")
    p.add_argument("--case-sensitive", action="store_true")
    p.add_argument("--max-size", type=parse_size, default="1MB",
                   help="Skip files larger than this (default: 1MB)")
    p.add_argument("--limit", type=int, default=50,
                   help="Maximum matches to show (default: 50)")
    p.add_argument("--include-hidden", action="store_true")
    p.set_defaults(func=cmd_content)

    p = sub.add_parser("undo", help="Reverse moves recorded in the undo "
                       "log (.organiser-moves.json).")
    p.add_argument("path", help="Folder whose moves to undo")
    p.add_argument("--log", help="Undo log file (default: "
                   "<folder>/.organiser-moves.json)")
    p.add_argument("--last", type=int,
                   help="Undo only the last N logged moves")
    p.add_argument("--apply", action="store_true",
                   help="Actually move files back (default is a dry-run)")
    p.set_defaults(func=cmd_undo)

    p = sub.add_parser("compare", help="List comparable image pairs, "
                       "or keep one and move the other(s) to quarantine.")
    p.add_argument("path", help="Folder to compare images in")
    p.add_argument("--source", choices=["similar", "duplicates", "both"],
                   default="both", help="Which pairs to show (default: both)")
    p.add_argument("--within-seconds", type=int, default=2,
                   help="Photos this close in time count as a burst "
                   "(default: 2)")
    p.add_argument("--keep", help="File to keep (stays where it is)")
    p.add_argument("--move", action="append",
                   help="File to move to quarantine (repeatable)")
    p.add_argument("--holding", choices=["_similar", "_duplicates"],
                   help="Holding folder (default: _duplicates for "
                   "duplicates, _similar otherwise)")
    p.add_argument("--apply", action="store_true",
                   help="Actually move the file(s) (default is a dry-run)")
    p.add_argument("--include-hidden", action="store_true")
    p.set_defaults(func=cmd_compare)

    p = sub.add_parser("purge", help="Permanently delete files in "
                       "_similar/ and _duplicates/ older than N days. "
                       "This is the tool's only permanent deletion.")
    p.add_argument("path", help="Folder whose holding folders to purge")
    p.add_argument("--days", type=int, default=30,
                   help="Only delete files older than this many days "
                   "(default: 30, counted from when the file was moved "
                   "into quarantine, else its modified date)")
    p.add_argument("--folder", choices=["similar", "duplicates", "both"],
                   default="both", help="Which holding folder(s) to purge "
                   "(default: both)")
    p.add_argument("--apply", action="store_true",
                   help="Actually delete the files (default is a dry-run "
                   "preview). No timer or background deletion ever runs.")
    p.add_argument("--include-hidden", action="store_true")
    p.set_defaults(func=cmd_purge)

    p = sub.add_parser("changes", help="Report what changed in a "
                       "folder since the last snapshot (first run "
                       "creates the snapshot).")
    p.add_argument("path", help="Folder to compare against its snapshot")
    p.add_argument("--since", metavar="DATE|LAST",
                   help="Only report changes for files modified on or "
                   "after YYYY-MM-DD; LAST (the default) compares "
                   "against the saved snapshot")
    p.add_argument("--update", action="store_true",
                   help="After reporting, save a fresh snapshot")
    p.add_argument("--big-size", type=parse_size, default="100MB",
                   help="New files at least this big are listed as big "
                   "new files (default: 100MB)")
    p.add_argument("--limit", type=int, default=50,
                   help="How many entries to list per section "
                   "(default: 50)")
    p.add_argument("--include-hidden", action="store_true")
    p.set_defaults(func=cmd_changes)

    p = sub.add_parser("tag", help="Tag files and find them by tag.")
    p.add_argument("--tags-file", help="Tags store (default: "
                   f"{DEFAULT_TAGS_FILE} in the current folder)")
    tag_sub = p.add_subparsers(dest="tag_cmd", required=True)
    t = tag_sub.add_parser("add", help="Add tag(s) to a file")
    t.add_argument("file")
    t.add_argument("tags", nargs="+")
    t = tag_sub.add_parser("remove", help="Remove tag(s) from a file")
    t.add_argument("file")
    t.add_argument("tags", nargs="+")
    t = tag_sub.add_parser("list", help="List tags")
    t.add_argument("--file", help="Show tags for one file only")
    t = tag_sub.add_parser("find", help="Find files with a tag")
    t.add_argument("tag")
    p.set_defaults(func=cmd_tag)

    p = sub.add_parser("report", help="Summary of a folder: totals, "
                       "largest files, undated photos, duplicates.")
    p.add_argument("path", help="Folder to report on")
    p.add_argument("--top", type=int, default=10,
                   help="How many largest files to list (default: 10)")
    p.add_argument("--export", help="Write the report to this file")
    p.add_argument("--format", choices=["json", "text"], default="json",
                   help="Export format (default: json; a .json path "
                   "forces JSON)")
    p.add_argument("--include-hidden", action="store_true")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("health", help="PC health check: disk space "
                       "per drive (PASS/WARN/FAIL), biggest folders, "
                       "largest files, old installers, empty folders, "
                       "uptime — read-only, never runs repairs.")
    p.add_argument("path", help="Folder to check (its drives are checked "
                   "too — on Windows C:, D:, E:, ...)")
    p.add_argument("--top", type=int, default=10,
                   help="How many biggest folders / largest files to list "
                   "(default: 10)")
    p.add_argument("--export", help="Write the health check to this file")
    p.add_argument("--format", choices=["json", "text"], default="json",
                   help="Export format (default: json; a .json path "
                   "forces JSON)")
    p.add_argument("--include-hidden", action="store_true")
    p.set_defaults(func=cmd_health)

    p = sub.add_parser("shortcuts", help="Find .lnk / .url shortcuts "
                       "whose target no longer exists (dry-run by "
                       "default).")
    p.add_argument("path", help="Folder to check for broken shortcuts")
    p.add_argument("--apply", action="store_true",
                   help="Move broken shortcuts to _broken-shortcuts/ "
                   "(never delete; unknown-target shortcuts are listed, "
                   "not moved)")
    p.add_argument("--include-hidden", action="store_true")
    p.set_defaults(func=cmd_shortcuts)

    p = sub.add_parser("schedule", help="Schedule a weekly preview: "
                       "a script that runs `report` on a folder and "
                       "saves it to a file. Preview only — never "
                       "--apply, never moves or deletes anything.")
    p.add_argument("--add", action="store_true",
                   help="Create the weekly schedule")
    p.add_argument("--list", action="store_true",
                   help="Show the current schedule")
    p.add_argument("--remove", action="store_true",
                   help="Remove the weekly schedule (the script file "
                   "is left in place)")
    p.add_argument("--folder", help="Folder the weekly report covers")
    p.add_argument("--day", choices=["MON", "TUE", "WED", "THU", "FRI",
                                     "SAT", "SUN"], default="SUN",
                   help="Weekday to run (default: SUN)")
    p.add_argument("--time", default="09:00",
                   help="Time to run, HH:MM (default: 09:00)")
    p.add_argument("--report", help="Where the weekly report is saved "
                   "(default: <folder>/organiser-weekly-report.json)")
    p.add_argument("--script", help="Where to write the generated "
                   "script (default: <folder>/organiser-weekly-preview"
                   ".bat on Windows, .sh elsewhere)")
    p.add_argument("--name", default=SCHEDULE_TASK_NAME,
                   help="Scheduled task name (default: "
                   "\"File Organiser weekly preview\")")
    p.add_argument("--script-only", action="store_true",
                   help="Only generate the script and print the command "
                   "to create the schedule; do not install it")
    p.set_defaults(func=cmd_schedule)

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
