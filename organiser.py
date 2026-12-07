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
  * Files are never deleted. Duplicates are moved to a
    _duplicates folder, never removed.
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
import sys
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

__version__ = "1.1.0"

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
MANAGED_DIRS = {"_duplicates", "Photos", "Documents", "Images",
                "Videos", "Audio", "Archives", "Other"}

DEFAULT_TAGS_FILE = ".organiser-tags.json"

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
# organise
# ---------------------------------------------------------------------------

def plan_organise(root: Path, mode: str, include_hidden: bool):
    """Return a list of (source, destination, kind) planned moves.

    Photos go to Photos/YYYY/MM/ by taken date; videos go to
    Videos/YYYY/MM/ by the same date logic (filename date, else
    modified date); other files go to their type folder. A Live
    Photo's .mov travels with its still into the same
    Photos/YYYY/MM/ folder.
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
        if "_duplicates" in src.relative_to(root).parts:
            continue
        ext = src.suffix.lower()
        if mode in ("all", "photos") and is_photo(src):
            taken, _source = photo_date(src)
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
            taken, _source = video_date(src)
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
# duplicates
# ---------------------------------------------------------------------------

def find_duplicate_groups(root: Path, min_size: int, include_hidden: bool):
    """Group files by (size, MD5); return groups with 2+ members."""
    by_size = defaultdict(list)
    for p in walk_files(root, include_hidden=include_hidden):
        # Don't treat the _duplicates folder as a source of new groups.
        if "_duplicates" in p.parts:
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
                     f"Old installers: {len(data['old_installers_180d_plus'])}"]
            out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\nReport exported to {out}")
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="organiser.py",
        description="Multi-purpose file organiser: organise photos and "
                    "files, find duplicates, search, tag and report. "
                    "Dry-run is the default — use --apply to move files. "
                    "Files are never deleted.")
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

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
