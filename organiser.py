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
  python3 organiser.py search <path> [--name TEXT] [--ext .jpg]
                                     [--min-size SIZE] [--max-size SIZE]
                                     [--after YYYY-MM-DD] [--before YYYY-MM-DD]
  python3 organiser.py tag add <file> <tag> [...]
  python3 organiser.py tag remove <file> <tag> [...]
  python3 organiser.py tag list [--file FILE]
  python3 organiser.py tag find <tag>
  python3 organiser.py report <path>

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

__version__ = "1.0.0"

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PHOTO_EXTS = {
    ".jpg", ".jpeg", ".png", ".heic", ".heif", ".tiff", ".tif",
    ".webp", ".gif", ".bmp", ".svg", ".raw", ".dng",
}

TYPE_FOLDERS = {
    "Documents": {
        ".pdf", ".doc", ".docx", ".txt", ".md", ".rtf", ".odt",
        ".xls", ".xlsx", ".ppt", ".pptx", ".csv", ".epub", ".pages",
    },
    "Images": PHOTO_EXTS,
    "Videos": {
        ".mp4", ".mov", ".avi", ".mkv", ".webm", ".wmv", ".m4v",
        ".mpg", ".mpeg", ".3gp",
    },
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


# ---------------------------------------------------------------------------
# organise
# ---------------------------------------------------------------------------

def plan_organise(root: Path, mode: str, include_hidden: bool):
    """Return a list of (source, destination, kind) planned moves."""
    plans = []
    for src in walk_files(root, include_hidden=include_hidden):
        # Never move the tool itself, and never re-organise files
        # already moved to _duplicates/ by the duplicates command.
        if src.name == "organiser.py":
            continue
        if "_duplicates" in src.relative_to(root).parts:
            continue
        ext = src.suffix.lower()
        if mode in ("all", "photos") and is_photo(src):
            taken, _source = photo_date(src)
            dest_dir = root / "Photos" / f"{taken.year:04d}" / f"{taken.month:02d}"
            dest = dest_dir / src.name
            if src.parent == dest_dir:
                continue  # already in place
            plans.append((src, dest, "photo"))
        elif mode in ("all", "files") and not is_photo(src):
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
          f"({by_kind.get('photo', 0)} photos, {by_kind.get('file', 0)} files)")
    for src, dest, kind in plans:
        print(f"  {kind}: {src.relative_to(root)} -> {dest.relative_to(root)}")

    if not args.apply:
        print("\nDry-run only — nothing was moved. "
              "Re-run with --apply to move the files.")
        return 0

    moved, skipped = 0, 0
    for src, dest, _kind in plans:
        try:
            dest = unique_dest(dest)
            if dest.exists() and md5_of(src) == md5_of(dest):
                print(f"  skip (identical copy already there): {src.name}")
                skipped += 1
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
            moved += 1
        except OSError as e:
            print(f"  ERROR moving {src}: {e}", file=sys.stderr)
            skipped += 1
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
    moved = 0
    for g in groups:
        for extra in g["members"][1:]:
            dest = unique_dest(dest_dir / extra.name)
            try:
                shutil.move(str(extra), str(dest))
                moved += 1
            except OSError as e:
                print(f"  ERROR moving {extra}: {e}", file=sys.stderr)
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
        return data if isinstance(data, dict) else {}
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
        if args.file:
            key = str(Path(args.file).resolve())
            print(f"{args.file}: {', '.join(data.get(key, [])) or '(no tags)'}")
        else:
            if not data:
                print("No tags stored.")
            for key in sorted(data):
                print(f"{key}: {', '.join(data[key])}")
        return 0

    if args.tag_cmd == "find":
        want = args.tag.lower()
        matches = [k for k, tags in data.items() if want in tags]
        if not matches:
            print(f"No files tagged '{args.tag}'.")
            return 0
        print(f"{len(matches)} file(s) tagged '{args.tag}':")
        for m in sorted(matches):
            print(f"  {m}")
        return 0

    print("Error: tag needs a subcommand (add / remove / list / find).",
          file=sys.stderr)
    return 2


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------

def cmd_report(args) -> int:
    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"Error: {root} is not a directory.", file=sys.stderr)
        return 2

    files = list(walk_files(root, include_hidden=args.include_hidden))
    total_size = 0
    by_ext = Counter()
    largest = []
    photos = undated = 0
    for p in files:
        try:
            size = p.stat().st_size
        except OSError:
            continue
        total_size += size
        by_ext[p.suffix.lower() or "(no extension)"] += 1
        largest.append((size, p))
        if is_photo(p):
            photos += 1
            _taken, source = photo_date(p)
            if source == "modified":
                undated += 1

    largest.sort(key=lambda r: r[0], reverse=True)
    groups = find_duplicate_groups(root, 0, args.include_hidden)
    dup_extra = sum(g["size"] * (len(g["members"]) - 1) for g in groups)

    print(f"Report for {root}")
    print(f"  Total files: {len(files)}")
    print(f"  Total size:  {human_size(total_size)}")
    print(f"  Photos:      {photos} ({undated} undated — no EXIF or "
          f"filename date, so modified date would be used)")
    print(f"  Duplicate groups: {len(groups)} "
          f"({human_size(dup_extra)} in extra copies)")
    print("  By extension:")
    for ext, count in by_ext.most_common(10):
        print(f"    {ext}: {count}")
    print(f"  Largest {min(args.top, len(largest))} file(s):")
    for size, p in largest[:args.top]:
        print(f"    {human_size(size):>10}  {p.relative_to(root)}")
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
    p.add_argument("--mode", choices=["all", "photos", "files"],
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
    p.add_argument("--include-hidden", action="store_true")
    p.set_defaults(func=cmd_search)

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
    p.add_argument("--include-hidden", action="store_true")
    p.set_defaults(func=cmd_report)

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
