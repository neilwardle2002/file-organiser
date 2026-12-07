# file-organiser

A single multi-purpose command-line tool, written in Python with
only the standard library, that can:

1. **Organise photos by taken date** — EXIF `DateTimeOriginal`,
   else a date in the filename (`YYYY-MM-DD`, `YYYYMMDD`, …),
   else the file's modified date — into `Photos/YYYY/MM/` folders.
   Videos are organised the same way, into `Videos/YYYY/MM/`,
   and a Live Photo's `.mov` travels with its still photo.
2. **Organise other files by type** — into `Documents/`, `Images/`,
   `Videos/`, `Audio/`, `Archives/` and `Other/` folders.
3. **Sort a Downloads-style folder in one go** (`sort`) — Music,
   Games, Films, Work Files for Luceco (EV docs), Learning
   (Tai Chi and Qigong), Books, Apps/Installers, Pictures,
   falling back to the type folders above.
4. **Find exact duplicates** by MD5 hash, and move extra copies
   to a `_duplicates/` folder (never delete them).
5. **Find similar photos** (`similar`) — same-time bursts,
   dark, blank/uniform and tiny (thumbnail-sized) shots.
   Heuristic only, preview first; flagged files go to
   `_similar/`, never deleted.
6. **Search files** by name substring, extension, size and
   modified-date range, and by text inside them (`search
   --contains`, or `content`).
7. **Tag files** with a simple JSON tags store, and find files by tag.
   Tags now follow a file when it moves.
8. **Bulk rename** (`rename`) — strip ` (1)`, ` (2)`, ` - Copy`
   suffixes, or replace text in filenames. Preview first.
9. **List empty folders** (`empty`) and **large files / old
   installers** (`large`). Empty folders are only removed with
   an explicit `--apply --remove-empty`, after being verified
   empty by file count.
10. **Undo** (`undo`) — every applied move is logged to
    `.organiser-moves.json` in the folder, and `undo` moves
    files back to where they were.
11. **Report a summary** — total files and size, largest files,
    undated photos, duplicate groups, similar-photo groups,
    empty folders, large files and old installers. Export it
    with `report --export report.json`.

## What's new in v1.1.0

All of the above items 1 (videos / Live Photos), 3, 5, 6
(content search), 7 (tags follow moves), 8, 9, 10 and 11
(export) are new in v1.1.0. The GUI also remembers the last
folder used and has buttons for Similar, Empty folders, Large
files, Sort Downloads, Rename, Content search, Export report
and Undo. See "New in v1.1.0" near the end of this file for
the details and the limitations (similar-photo detection is
a heuristic, not an exact test).

## Safety first

- **Dry-run is the default.** `organise`, `duplicates`, `similar`,
  `sort` and `rename` only show what they *would* do. Nothing
  is moved unless you add `--apply`.
- **Files are never deleted.** Duplicate extras are moved to
  `_duplicates/`, similar-photo extras to `_similar/`, where you
  can check them and restore them. There is no delete command
  at all — the one exception is `empty --apply --remove-empty`,
  which removes only folders verified to contain 0 files,
  and only when you ask for it explicitly.
- **Every applied move is logged** to `.organiser-moves.json`
  in the folder, so `undo` can move files back.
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
  `organise` on the command line. Nothing moves yet. Videos go
  to `Videos/YYYY/MM/`; a Live Photo's `.mov` follows its still.
- **Duplicates** — shows the exact-duplicate groups and how much
  space the extra copies use. Nothing moves yet.
- **Sort Downloads** — previews sorting a Downloads-style folder
  into Music / Games / Films / Work Files / Learning / Books /
  Installers. Nothing moves yet.
- **Similar** — previews similar / dark / blank photos. Nothing
  moves yet; Apply moves flagged files to `_similar/`.
- **Empty folders** — lists folders with 0 files. Apply (with a
  confirmation) removes only those verified-empty folders.
- **Large files** — lists the largest files and old installers.
- **Rename (preview)** — previews stripping ` (1)` / ` - Copy`
  suffixes from filenames.
- **Content search** — type the text in "Name contains" and
  press Content search to find files containing it.
- **Export report** — asks where to save the report (JSON).
- **Undo (preview)** — previews moving files back to where
  they were, from `.organiser-moves.json`. Apply reverses them.
- **Report** — shows the folder summary.
- **Apply** — only enabled after an Organise, Duplicates, Sort,
  Similar, Empty folders, Rename or Undo preview, and only
  applies that previewed action. It asks "are you sure?" first.
  Duplicates are moved to `_duplicates/`; files are never deleted.
- **Clear** — empties the results area and disarms Apply.
- The GUI remembers the last folder used (saved in
  `~/.file-organiser.json`) and re-opens on it next time.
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
  **Releases** page and download `FileOrganiser.exe` (the GUI),
  `organiser.exe` (the command-line tool) and/or
  `sync_bridge.exe` (the sync bridge — see "Sync with Muse"
  below) from the latest release. Double-click
  `FileOrganiser.exe` to open the window; run `organiser.exe`
  or `sync_bridge.exe` from a terminal for the command-line
  tools.
- **Development build:** on the repository's **Actions** tab,
  open the latest "Build Windows exe" run and download the
  `FileOrganiser-windows` artifact. It contains the same three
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

## Sync with Muse

Muse runs in the cloud and **cannot reach your PC directly** —
there is no Muse program sitting on your computer, and your PC
does not expose its files to the internet. So the PC pushes
information *out* instead, and that is what `sync_bridge.py`
(`sync_bridge.exe` on Windows) does. It lets Muse help organise
your Desktop or Downloads without Muse ever touching the PC.

**The flow, in plain language:**

1. **Snapshot — on your PC.** Run the sync bridge on the folder
   you want tidied. This writes a `manifest.json` — a list of
   the files (name, size, modified date, type, photo date, MD5
   hash) — plus a human-readable `summary.txt`, into a sync
   folder of your choice:

   ```bash
   # Windows (Command Prompt / PowerShell)
   sync_bridge.exe snapshot "C:\Users\Neil\Desktop" --out "C:\Users\Neil\Desktop-sync"

   # Or with Python
   python3 sync_bridge.py snapshot ~/Desktop --out ~/Desktop-sync
   ```

   **No file contents leave your PC at this step.** The
   manifest is a description of the files, not the files
   themselves. Only if you add `--include-contents` are small
   files (under 25 MB) copied into `sync-folder/files/` so
   Muse can look inside a specific file — and even then, only
   files you put in that sync folder.

2. **Share the sync folder.** Put the sync folder in Google
   Drive (or push it to a private GitHub repo) and tell Muse
   where it is. Muse reads `manifest.json` and `summary.txt`
   and sends back a `plan.json` — a list of proposed moves,
   using the same rules as `organise` (photos by taken date
   into `Photos/YYYY/MM/`, other files by type).

   You can also make a plan yourself, on the PC, without Muse:

   ```bash
   sync_bridge.exe plan --manifest "C:\Users\Neil\Desktop-sync\manifest.json" --out "C:\Users\Neil\Desktop-sync\plan.json"
   ```

3. **Apply — on your PC.** Save Muse's `plan.json` into the
   sync folder, then run apply. **Dry-run is the default**: it
   prints every move first and moves nothing.

   ```bash
   # Preview only (dry-run)
   sync_bridge.exe apply --plan "C:\Users\Neil\Desktop-sync\plan.json" --root "C:\Users\Neil\Desktop"

   # Actually move the files, after checking the preview
   sync_bridge.exe apply --plan "C:\Users\Neil\Desktop-sync\plan.json" --root "C:\Users\Neil\Desktop" --apply
   ```

**Safety, same as the rest of the tool:**

- Nothing moves without `--apply`, and **nothing is ever
  deleted**.
- Before moving a file, apply re-checks it against the
  manifest: if its size or MD5 hash changed since the snapshot
  (because you edited or replaced it), that move is skipped.
- If a destination file already exists, the moved file is
  renamed with a `(1)`, `(2)`, … suffix instead of overwriting
  it; if the destination is an identical copy, the move is
  skipped.
- Every apply writes `applied.json` (next to the plan) logging
  what moved and what was skipped.
- The sync folder must not be inside the folder being
  snapshotted — the tool refuses that, so a manifest never
  ends up listed as a file to organise.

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

## New in v1.1.0

### Videos by date and Live Photos

`organise` now puts videos in `Videos/YYYY/MM/` using the same
date logic as photos (filename date, else modified date), and a
Live Photo's `.mov` (same stem as a `.heic`/`.jpg` in the same
folder) moves with its still into `Photos/YYYY/MM/`. HEIC files
were already treated as photos; without EXIF they fall back to
filename / modified date, as before.

```bash
python3 organiser.py organise ~/Pictures --mode videos
```

### Similar photos

```bash
python3 organiser.py similar ~/Pictures
python3 organiser.py similar ~/Pictures --apply   # moves flagged files to _similar/
```

Groups are: same-time bursts (photos within 2 seconds, sizes
within 20% of each other — use `--within-seconds` to change
this), dark shots (mean brightness under 12), blank/uniform
shots (brightness spread under 5), and tiny shots (under 2 KB
and under 100×100 px). Brightness is measured from real pixels
when Pillow is installed; without Pillow, dark/blank detection
is skipped rather than guessed. This is a heuristic — always
check the preview. Nothing is deleted; flagged files go to
`_similar/`.

### Tags follow the file

The v1.0 bug is fixed: when `organise`, `duplicates`, `sort`,
`rename` or `undo` moves a tagged file, its tag entry is moved
to the new path in `.organiser-tags.json`. `tag find` / `tag list`
also repair a stale entry if a file with the same name is found
under the tags file's folder, and mark entries whose file cannot
be found at all as `[file not at this path]` instead of
pretending the old path is current.

### Sort Downloads

```bash
python3 organiser.py sort ~/Downloads
python3 organiser.py sort ~/Downloads --dest D:/ --apply
```

Loose files at the top of the folder are sorted into Music;
Games/Game Archives, Games/Saves; Films; Work Files for
Luceco/EV Docs; Learning/Tai Chi and Qigong; books; Archive -
Apps & Installers/Installers; Pictures; or the generic type
folders. Subfolders are left alone — a book folder, for
example, stays intact for Calibre. Use `--dest` to sort into a
different root (e.g. the long-term drive).

### Empty folders, large files, old installers

```bash
python3 organiser.py empty ~/Downloads
python3 organiser.py empty ~/Downloads --apply --remove-empty
python3 organiser.py large ~/Downloads --min-size 100MB --installers --older-than 180
```

`empty` lists folders with 0 files, checked by file count
(never by a rounded size). Removal needs both `--apply` and
`--remove-empty`, and each folder is re-verified empty at
removal time. `large` lists the biggest files and, with
`--installers`, installer files older than the given days.

### Bulk rename

```bash
python3 organiser.py rename ~/Downloads --strip-copies
python3 organiser.py rename ~/Downloads --strip-copies --replace "IMG_=Photo_" --apply
```

`--strip-copies` removes ` (1)`, ` (2)`, ` - Copy` and ` Copy`
suffixes; `--replace OLD=NEW` can be repeated. Preview first;
`--apply` renames in place and logs the moves for undo.

### Content search and report export

```bash
python3 organiser.py content ~/Documents --text "invoice"
python3 organiser.py search ~/Documents --contains invoice
python3 organiser.py report ~/Pictures --export report.json
python3 organiser.py report ~/Pictures --export report.txt --format text
```

Content search reads text files (`.txt`, `.md`, `.csv`, `.log`,
`.json`, `.py`, …) up to 1 MB by default (`--max-size`), and
shows `file:line: matching text`. `report --export` writes the
full report as JSON (default) or text.

### Undo

Every applied move (`organise`, `duplicates`, `similar`, `sort`,
`rename`) is appended to `.organiser-moves.json` in the folder.

```bash
python3 organiser.py undo ~/Pictures
python3 organiser.py undo ~/Pictures --apply
python3 organiser.py undo ~/Pictures --last 5 --apply
```

Undo previews first, reverses moves in reverse order, and
removes the undone entries from the log. It does not undo
empty-folder removal (there is no record of a deleted folder
to restore).

## Licence

MIT — see `LICENSE`.
