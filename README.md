# file-organiser

A single multi-purpose command-line tool, written in Python with
only the standard library, that can:

1. **Organise photos by taken date** — EXIF `DateTimeOriginal`,
   else a date in the filename (`YYYY-MM-DD`, `YYYYMMDD`, …),
   else the file's modified date — into `Photos/YYYY/MM/` folders.
2. **Organise other files by type** — into `Documents/`, `Images/`,
   `Videos/`, `Audio/`, `Archives/` and `Other/` folders.
3. **Find exact duplicates** by MD5 hash, and move extra copies
   to a `_duplicates/` folder (never delete them).
4. **Search files** by name substring, extension, size and
   modified-date range.
5. **Tag files** with a simple JSON tags store, and find files by tag.
6. **Report a summary** — total files and size, largest files,
   undated photos, and duplicate groups.

## Safety first

- **Dry-run is the default.** `organise` and `duplicates` only
  show what they *would* do. Nothing is moved unless you add
  `--apply`.
- **Files are never deleted.** Duplicate extras are moved to
  `_duplicates/`, where you can check them and restore them.
  There is no delete command at all.
- **Hidden files are skipped by default** (use `--include-hidden`
  to include them).
- **Symlinks are never followed.** Symlinked files and folders
  are skipped.
- If a destination file already exists, the moved file is renamed
  with a `(1)`, `(2)`, … suffix instead of overwriting it. If the
  destination is an identical copy (same MD5), the move is skipped.

## Install / run

Requires Python 3.9 or later. No installation is needed.

```bash
python3 organiser.py --help
python3 organiser.py organise --help
```

Pillow is **optional**. If it is installed, EXIF dates are read
with Pillow; if not, a small built-in JPEG EXIF reader is used
instead, and photos without EXIF fall back to the filename date
and then the modified date. To install Pillow:

```bash
pip install -r requirements.txt   # Pillow only, optional
```

## GUI (desktop window)

There is also a simple desktop version, `gui.py`, using Tkinter
only — Tkinter comes with Python, so there are no extra
dependencies to install.

```bash
python3 gui.py
```

The window is titled "File Organiser" and has:

- **Folder + Browse…** — pick the folder to work on.
- **Search** — type part of a filename in "Name contains" and/or
  an extension (e.g. `.jpg`), then press **Search**. Results
  appear in the preview/results area.
- **Tag a file** — pick a file with "Browse file…", type one or
  more tags, then **Add tag**; or type a tag and press **Find tag**
  to list files with that tag. Tags are stored in
  `.organiser-tags.json` inside the chosen folder.
- **Organise (preview)** — shows what would move, exactly as
  `organise` on the command line. Nothing moves yet.
- **Duplicates** — shows the exact-duplicate groups and how much
  space the extra copies use. Nothing moves yet.
- **Report** — shows the folder summary.
- **Apply** — only enabled after an Organise or Duplicates
  preview, and only applies that previewed action. It asks
  "are you sure?" first. Duplicates are moved to `_duplicates/`;
  files are never deleted.
- **Clear** — empties the results area and disarms Apply.
- A **status bar** at the bottom says what just happened.

The GUI does not duplicate any of the tool's logic: every button
calls the same functions in `organiser.py` and shows exactly the
output the command-line tool would show. If a preview looks
wrong, just close the window — nothing has moved.

On a computer with no display (e.g. a server over SSH), the
window cannot open; use the command-line tool instead.

## Download the Windows .exe

You do not need Python installed to run the Windows version —
the `.exe` files are built with PyInstaller and include
everything they need.

- **Released version (recommended):** go to the repository's
  **Releases** page and download `FileOrganiser.exe` (the GUI)
  and/or `organiser.exe` (the command-line tool) from the
  latest release. Double-click `FileOrganiser.exe` to open
  the window; run `organiser.exe` from a terminal for the
  command-line tool.
- **Development build:** on the repository's **Actions** tab,
  open the latest "Build Windows exe" run and download the
  `FileOrganiser-windows` artifact. It contains the same two
  `.exe` files, built from the latest code on `main`, and is
  kept for 30 days.

The `.exe` files are built automatically by GitHub Actions
(see `.github/workflows/build-exe.yml`) on every push to
`main`, every pull request to `main`, and every tag matching
`v*`.

### Making a release build

To make a new release with the `.exe` files attached:

```bash
git tag v1.0.0
git push origin v1.0.0
```

Pushing the tag starts the workflow, which builds both `.exe`
files and attaches them to the GitHub Release for that tag.
Use a new tag each time, e.g. `v1.0.1`, `v1.1.0`.

Windows may show a SmartScreen warning the first time you run
an `.exe` downloaded from the internet — that is normal for a
newly built, unsigned program. Click "More info" then "Run
anyway" if you trust the download (it came from your own
repository's Releases page).

## Examples

All examples use a test folder. Try them on a **copy** of your
files first.

### Organise — preview, then apply

```bash
# Preview what would move (dry-run, the default)
python3 organiser.py organise ~/Pictures

# Only photos, preview
python3 organiser.py organise ~/Pictures --mode photos

# Actually move the files
python3 organiser.py organise ~/Pictures --apply
```

A photo called `2015-10-13 10.44.02.jpg` goes to
`Photos/2015/10/2015-10-13 10.44.02.jpg`.
A file called `report.pdf` goes to `Documents/report.pdf`.

### Duplicates — preview, then move extras

```bash
# Report duplicate groups and how much space the extras use
python3 organiser.py duplicates ~/Pictures

# Move extra copies to ~/Pictures/_duplicates/ (keeps the
# earliest-modified copy of each group)
python3 organiser.py duplicates ~/Pictures --apply

# Ignore files smaller than 1 KB
python3 organiser.py duplicates ~/Pictures --min-size 1KB
```

### Search

```bash
# By name
python3 organiser.py search ~/Pictures --name swan

# By extension
python3 organiser.py search ~/Pictures --ext .jpg

# By size
python3 organiser.py search ~/Pictures --min-size 1MB --max-size 10MB

# By modified date
python3 organiser.py search ~/Pictures --after 2020-01-01 --before 2020-12-31

# Combine them, show at most 20 results
python3 organiser.py search ~/Pictures --name IMG --ext .jpg --limit 20
```

### Tag

Tags are stored in `.organiser-tags.json` in the current folder
(use `--tags-file` to put the store somewhere else).

```bash
# Tag a file (tags are lower-cased)
python3 organiser.py tag add ~/Pictures/Photos/2020/12/swan.jpg lake shrewsbury

# Remove a tag
python3 organiser.py tag remove ~/Pictures/Photos/2020/12/swan.jpg shrewsbury

# List all tags, or the tags for one file
python3 organiser.py tag list
python3 organiser.py tag list --file ~/Pictures/Photos/2020/12/swan.jpg

# Find files with a tag
python3 organiser.py tag find lake
```

### Report

```bash
python3 organiser.py report ~/Pictures
python3 organiser.py report ~/Pictures --top 5
```

Example output:

```
Report for /home/neil/Pictures
  Total files: 128
  Total size:  2.4 GB
  Photos:      96 (3 undated — no EXIF or filename date, so modified date would be used)
  Duplicate groups: 4 (18.2 MB in extra copies)
  By extension:
    .jpg: 96
    .mp4: 12
    ...
  Largest 10 file(s):
    ...
```

"Undated" means a photo had no EXIF date and no date in its
filename, so the modified date would be used to place it. Those
photos are still organised — just check them afterwards.

## How dates are found for photos

1. EXIF `DateTimeOriginal` (tag 36867), then EXIF `DateTime`
   (tag 306) — via Pillow if installed, otherwise via the
   built-in JPEG EXIF reader.
2. A date in the filename, e.g. `2020-12-29`, `2020_12_29`,
   `20201229`, `2015-10-13 10.44.02.mp4`.
3. The file's modified date (last resort; the photo is then
   counted as "undated" in `report`).

## Credits / inspiration

This tool is **newly written code, inspired by** these projects —
it does not copy code from them:

- **Elodie** (jmathai/elodie) — EXIF-based photo organising.
- **GooglePhotosTakeoutHelper** (TheLastGimbus/GooglePhotosTakeoutHelper)
  — organising a Google Takeout archive into chronological folders.
- **Czkawka** (qarmin/czkawka) — multi-functional duplicate /
  similar-file finder.
- **fclones** (pkolaczk/fclones) — efficient duplicate file finder.
- **TagStudio** (TagStudioDev/TagStudio) — photo and file
  management with tagging.
- **ripgrep** (BurntSushi/ripgrep) — fast recursive file search.
- **Files** (files-community/Files) — a modern file manager.
- **Local-File-Organizer** (QiuYannnn/Local-File-Organizer) —
  AI-assisted local file organisation.
- **llama-fs** (iyaja/llama-fs) — a self-organising file system.

If you reuse or fork any of those projects directly, follow
their licences and keep their credits — do not treat this
tool's MIT licence as covering their code.

## Licence

MIT — see `LICENSE`.
